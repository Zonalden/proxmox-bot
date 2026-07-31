from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from proxmoxer import ProxmoxAPI

from config import Settings


class ProxmoxClient:
    def __init__(self, settings: Settings):
        kwargs: dict[str, Any] = {
            "host": settings.proxmox_host,
            "port": settings.proxmox_port,
            "user": settings.proxmox_user,
            "verify_ssl": settings.proxmox_verify_ssl,
        }
        if settings.proxmox_token_value:
            kwargs["token_name"] = settings.proxmox_token_name
            kwargs["token_value"] = settings.proxmox_token_value
        else:
            kwargs["password"] = settings.proxmox_password

        self._api = ProxmoxAPI(**kwargs)

    # --- Cluster / Nodes ---

    def cluster_status(self) -> list[dict]:
        return self._api.cluster.status.get()

    def cluster_resources(self) -> list[dict]:
        return self._api.cluster.resources.get()

    def nodes(self) -> list[dict]:
        return self._api.nodes.get()

    def node_status(self, node: str) -> dict:
        return self._api.nodes(node).status.get()

    def node_version(self, node: str) -> dict:
        return self._api.nodes(node).version.get()

    def node_services(self, node: str) -> list[dict]:
        return self._api.nodes(node).services.get()

    # --- VMs & Containers ---

    def vms(self, node: str) -> list[dict]:
        return self._api.nodes(node).qemu.get()

    def containers(self, node: str) -> list[dict]:
        return self._api.nodes(node).lxc.get()

    def vm_status(self, node: str, vmid: int) -> dict:
        return self._api.nodes(node).qemu(vmid).status.current.get()

    def ct_status(self, node: str, vmid: int) -> dict:
        return self._api.nodes(node).lxc(vmid).status.current.get()

    def vm_config(self, node: str, vmid: int) -> dict:
        return self._api.nodes(node).qemu(vmid).config.get()

    def ct_config(self, node: str, vmid: int) -> dict:
        return self._api.nodes(node).lxc(vmid).config.get()

    def vm_has_agent(self, node: str, vmid: int) -> bool:
        try:
            info = self._api.nodes(node).qemu(vmid).agent("info").get()
            return bool(info.get("result"))
        except Exception:
            return False

    # --- Terminal / Execute ---

    def terminal_targets(self) -> list[dict]:
        targets: list[dict] = []
        for node_info in self.nodes():
            node = node_info["node"]
            targets.append(
                {
                    "kind": "node",
                    "node": node,
                    "vmid": None,
                    "name": node,
                    "label": f"🖧 Нода {node}",
                }
            )
            for ct in self.containers(node):
                if ct.get("status") != "running":
                    continue
                name = ct.get("name") or f"CT-{ct['vmid']}"
                targets.append(
                    {
                        "kind": "lxc",
                        "node": node,
                        "vmid": int(ct["vmid"]),
                        "name": name,
                        "label": f"📦 {name} (CT {ct['vmid']})",
                    }
                )
            for vm in self.vms(node):
                if vm.get("status") != "running":
                    continue
                name = vm.get("name") or f"VM-{vm['vmid']}"
                if not self.vm_has_agent(node, int(vm["vmid"])):
                    continue
                targets.append(
                    {
                        "kind": "qemu",
                        "node": node,
                        "vmid": int(vm["vmid"]),
                        "name": name,
                        "label": f"🖥 {name} (VM {vm['vmid']})",
                    }
                )
        return targets

    def execute_command(self, kind: str, node: str, command: str, vmid: int | None = None) -> str:
        command = command.strip()
        if not command:
            return "(пустая команда)"

        if kind == "node":
            return self._execute_on_node(node, command)
        if kind == "lxc" and vmid is not None:
            return self._execute_on_lxc(node, vmid, command)
        if kind == "qemu" and vmid is not None:
            return self._execute_on_qemu(node, vmid, command)
        raise ValueError(f"Неизвестный тип терминала: {kind}")

    def _execute_on_node(self, node: str, command: str) -> str:
        result = self._api.nodes(node).execute.post(
            commands=["/bin/bash", "-c", command],
        )
        return self._collect_execute_output(node, result)

    def _execute_on_lxc(self, node: str, vmid: int, command: str) -> str:
        result = self._api.nodes(node).execute.post(
            commands=[
                "/usr/sbin/pct",
                "exec",
                str(vmid),
                "--",
                "/bin/bash",
                "-c",
                command,
            ],
        )
        return self._collect_execute_output(node, result)

    def _execute_on_qemu(self, node: str, vmid: int, command: str) -> str:
        result = self._api.nodes(node).qemu(vmid).agent.post(
            command=["exec", "/bin/bash", "-c", command],
        )
        if isinstance(result, dict):
            if "out-data" in result:
                import base64

                out = base64.b64decode(result["out-data"]).decode("utf-8", errors="replace")
                err = ""
                if result.get("err-data"):
                    err = base64.b64decode(result["err-data"]).decode("utf-8", errors="replace")
                return (out + err).strip() or "(нет вывода)"
            if "pid" in result:
                return self._wait_qemu_agent_pid(node, vmid, int(result["pid"]))
        return str(result)

    def _wait_qemu_agent_pid(self, node: str, vmid: int, pid: int, timeout: int = 30) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            status = self._api.nodes(node).qemu(vmid).agent.post(
                command="exec-status",
                pid=pid,
            )
            if status.get("exited") == 1:
                import base64

                out = ""
                err = ""
                if status.get("out-data"):
                    out = base64.b64decode(status["out-data"]).decode("utf-8", errors="replace")
                if status.get("err-data"):
                    err = base64.b64decode(status["err-data"]).decode("utf-8", errors="replace")
                combined = (out + err).strip()
                code = status.get("exitcode", 0)
                return combined or f"(код выхода: {code})"
            time.sleep(0.5)
        return "⏱ Таймаут ожидания выполнения команды"

    def _collect_execute_output(self, node: str, result: Any) -> str:
        if isinstance(result, str):
            return result.strip() or "(нет вывода)"
        if isinstance(result, dict):
            if "data" in result:
                return str(result["data"]).strip() or "(нет вывода)"
            if "upid" in result:
                return self._wait_task_output(node, result["upid"])
            if "pid" in result:
                return self._wait_task_output(node, f"UPID:{node}:{result['pid']}")
        if result is None:
            return "(нет вывода)"
        return str(result).strip()

    def _wait_task_output(self, node: str, upid: str, timeout: int = 30) -> str:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                status = self.task_status(node, upid)
                if status.get("status") in ("stopped", "OK"):
                    logs = self.task_log(node, upid, limit=200)
                    lines = [entry.get("t", "") for entry in logs if entry.get("t")]
                    return "\n".join(lines).strip() or "(нет вывода)"
            except Exception:
                pass
            time.sleep(0.5)
        return "⏱ Таймаут ожидания выполнения команды"

    # --- Power actions ---

    def vm_start(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.start.post()

    def vm_stop(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.stop.post()

    def vm_shutdown(self, node: str, vmid: int, timeout: int = 60) -> str:
        return self._api.nodes(node).qemu(vmid).status.shutdown.post(timeout=timeout)

    def vm_reboot(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.reboot.post()

    def vm_reset(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.reset.post()

    def vm_suspend(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.suspend.post()

    def vm_resume(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).qemu(vmid).status.resume.post()

    def ct_start(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).lxc(vmid).status.start.post()

    def ct_stop(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).lxc(vmid).status.stop.post()

    def ct_shutdown(self, node: str, vmid: int, timeout: int = 60) -> str:
        return self._api.nodes(node).lxc(vmid).status.shutdown.post(timeout=timeout)

    def ct_reboot(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).lxc(vmid).status.reboot.post()

    def ct_suspend(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).lxc(vmid).status.suspend.post()

    def ct_resume(self, node: str, vmid: int) -> str:
        return self._api.nodes(node).lxc(vmid).status.resume.post()

    # --- Snapshots ---

    def vm_snapshots(self, node: str, vmid: int) -> list[dict]:
        return self._api.nodes(node).qemu(vmid).snapshot.get()

    def ct_snapshots(self, node: str, vmid: int) -> list[dict]:
        return self._api.nodes(node).lxc(vmid).snapshot.get()

    def vm_snapshot_create(self, node: str, vmid: int, name: str, description: str = "") -> str:
        return self._api.nodes(node).qemu(vmid).snapshot.post(
            snapname=name, description=description
        )

    def ct_snapshot_create(self, node: str, vmid: int, name: str, description: str = "") -> str:
        return self._api.nodes(node).lxc(vmid).snapshot.post(
            snapname=name, description=description
        )

    def vm_snapshot_delete(self, node: str, vmid: int, snapname: str) -> str:
        return self._api.nodes(node).qemu(vmid).snapshot(snapname).delete()

    def ct_snapshot_delete(self, node: str, vmid: int, snapname: str) -> str:
        return self._api.nodes(node).lxc(vmid).snapshot(snapname).delete()

    def vm_snapshot_rollback(self, node: str, vmid: int, snapname: str) -> str:
        return self._api.nodes(node).qemu(vmid).snapshot(snapname).rollback.post()

    def ct_snapshot_rollback(self, node: str, vmid: int, snapname: str) -> str:
        return self._api.nodes(node).lxc(vmid).snapshot(snapname).rollback.post()

    # --- Tasks ---

    def cluster_tasks(self, limit: int = 30) -> list[dict]:
        return self._api.cluster.tasks.get(limit=limit)

    def node_tasks(self, node: str, limit: int = 30) -> list[dict]:
        return self._api.nodes(node).tasks.get(limit=limit)

    def task_status(self, node: str, upid: str) -> dict:
        return self._api.nodes(node).tasks(upid).status.get()

    def task_log(self, node: str, upid: str, start: int = 0, limit: int = 50) -> list[dict]:
        return self._api.nodes(node).tasks(upid).log.get(start=start, limit=limit)

    def task_stop(self, node: str, upid: str) -> str:
        return self._api.nodes(node).tasks(upid).delete()

    # --- Storage ---

    def node_storages(self, node: str) -> list[dict]:
        return self._api.nodes(node).storage.get()

    def storage_status(self, node: str, storage: str) -> dict:
        return self._api.nodes(node).storage(storage).status.get()

    def storage_content(self, node: str, storage: str) -> list[dict]:
        return self._api.nodes(node).storage(storage).content.get()

    # --- Backups ---

    def vm_backups(self, node: str, vmid: int) -> list[dict]:
        items = []
        for storage in self.node_storages(node):
            if "backup" not in storage.get("content", ""):
                continue
            try:
                content = self._api.nodes(node).storage(storage["storage"]).content.get(
                    vmid=vmid
                )
                for item in content:
                    item["storage"] = storage["storage"]
                    items.append(item)
            except Exception:
                continue
        return items

    # --- Helpers ---

    def all_guests(self) -> list[dict]:
        guests: list[dict] = []
        for node in self.nodes():
            node_name = node["node"]
            for vm in self.vms(node_name):
                vm["node"] = node_name
                vm["type"] = "qemu"
                guests.append(vm)
            for ct in self.containers(node_name):
                ct["node"] = node_name
                ct["type"] = "lxc"
                guests.append(ct)
        return guests

    def find_guest(self, vmid: int) -> dict | None:
        for guest in self.all_guests():
            if int(guest["vmid"]) == vmid:
                return guest
        return None

    # --- Guest details / network / create ---

    def guest_ha_state(self, vmid: int, guest_type: str) -> str:
        for res in self.cluster_resources():
            if res.get("vmid") == vmid and res.get("type") == guest_type:
                state = res.get("hastate") or "none"
                if state in ("", "none", None):
                    return "нет"
                return state
        return "нет"

    def next_vmid(self) -> int:
        return int(self._api.cluster.nextid.get())

    def list_templates(self, node: str) -> list[dict]:
        templates = []
        for storage in self.node_storages(node):
            content_types = storage.get("content", "")
            if "vztmpl" not in content_types and "iso" not in content_types:
                continue
            try:
                items = self._api.nodes(node).storage(storage["storage"]).content.get()
                for item in items:
                    item["storage"] = storage["storage"]
                    templates.append(item)
            except Exception:
                continue
        return templates

    def create_ct(
        self,
        node: str,
        vmid: int,
        hostname: str,
        ostemplate: str,
        storage: str,
        password: str,
        cores: int = 2,
        memory_mb: int = 2048,
        disk_gb: int = 8,
        bridge: str = "vmbr0",
    ) -> str:
        return self._api.nodes(node).lxc.post(
            vmid=vmid,
            hostname=hostname,
            ostemplate=ostemplate,
            storage=storage,
            password=password,
            cores=cores,
            memory=memory_mb,
            rootfs=f"{storage}:{disk_gb}",
            net0=f"name=eth0,bridge={bridge},ip=dhcp",
            unprivileged=1,
            start=1,
        )

    def create_vm(
        self,
        node: str,
        vmid: int,
        name: str,
        storage: str,
        cores: int = 2,
        memory_mb: int = 2048,
        disk_gb: int = 32,
        bridge: str = "vmbr0",
    ) -> str:
        return self._api.nodes(node).qemu.post(
            vmid=vmid,
            name=name,
            cores=cores,
            memory=memory_mb,
            scsihw="virtio-scsi-pci",
            scsi0=f"{storage}:{disk_gb}",
            net0=f"virtio,bridge={bridge}",
            ostype="l26",
            agent=1,
        )

    def ct_interfaces(self, node: str, vmid: int) -> list[dict]:
        try:
            return self._api.nodes(node).lxc(vmid).interfaces.get()
        except Exception:
            return []

    def ct_firewall_rules(self, node: str, vmid: int) -> list[dict]:
        try:
            return self._api.nodes(node).lxc(vmid).firewall.rules.get()
        except Exception:
            return []

    def vm_firewall_rules(self, node: str, vmid: int) -> list[dict]:
        try:
            return self._api.nodes(node).qemu(vmid).firewall.rules.get()
        except Exception:
            return []

    def guest_network_info(
        self, node: str, vmid: int, guest_type: str, config: dict, status: dict
    ) -> dict:
        ips: list[str] = []
        ports: list[str] = []
        nets: list[str] = []

        for key, val in sorted(config.items()):
            if not key.startswith("net"):
                continue
            nets.append(f"{key}: {val}")
            if isinstance(val, str):
                for part in val.split(","):
                    part = part.strip()
                    if part.startswith("ip=") and part != "ip=dhcp":
                        ips.append(part[3:])
                    if part.startswith("gw="):
                        ips.append(f"gw {part[3:]}")

        if guest_type == "lxc" and status.get("status") == "running":
            for iface in self.ct_interfaces(node, vmid):
                name = iface.get("name", "?")
                for addr in iface.get("inet", []) or []:
                    ips.append(f"{name}: {addr}")
                for addr in iface.get("inet6", []) or []:
                    if not addr.startswith("fe80"):
                        ips.append(f"{name}: {addr}")

        if guest_type == "qemu" and status.get("status") == "running":
            try:
                ifaces = self._api.nodes(node).qemu(vmid).agent("network-get-interfaces").get()
                result = ifaces.get("result", [])
                for iface in result:
                    iname = iface.get("name", "?")
                    for addr in iface.get("ip-addresses", []):
                        if addr.get("ip-address-type") == "ipv4":
                            ips.append(f"{iname}: {addr['ip-address']}")
            except Exception:
                pass

        rules = (
            self.ct_firewall_rules(node, vmid)
            if guest_type == "lxc"
            else self.vm_firewall_rules(node, vmid)
        )
        for rule in rules:
            if rule.get("enable") == 0:
                continue
            proto = rule.get("proto", "")
            dport = rule.get("dport", "")
            sport = rule.get("sport", "")
            action = rule.get("action", "")
            if dport or sport:
                ports.append(f"{action} {proto} dport={dport} sport={sport}".strip())

        return {
            "ips": list(dict.fromkeys(ips)),
            "ports": ports,
            "nets": nets,
        }

    def guest_full_detail(
        self, node: str, vmid: int, guest_type: str
    ) -> tuple[dict, dict, dict]:
        if guest_type == "qemu":
            status = self.vm_status(node, vmid)
            config = self.vm_config(node, vmid)
        else:
            status = self.ct_status(node, vmid)
            config = self.ct_config(node, vmid)
        network = self.guest_network_info(node, vmid, guest_type, config, status)
        ha = self.guest_ha_state(vmid, guest_type)
        return status, config, {"network": network, "ha": ha}


    def live_snapshot(self, node: str | None = None) -> dict:
        guests = self.all_guests()
        if node:
            guests = [g for g in guests if g.get("node") == node]

        running = sum(1 for g in guests if g.get("status") == "running")
        stopped = len(guests) - running

        tasks = self.node_tasks(node, limit=15) if node else self.cluster_tasks(limit=15)
        active_tasks = [t for t in tasks if t.get("status") == "running"]

        guest_lines = []
        for g in guests[:25]:
            cpu = g.get("cpu", 0) * 100
            guest_lines.append(
                {
                    "vmid": g["vmid"],
                    "name": g.get("name", f"id-{g['vmid']}"),
                    "node": g.get("node", "?"),
                    "type": g.get("type", "?"),
                    "status": g.get("status", "?"),
                    "cpu": cpu,
                }
            )

        return {
            "time": datetime.now().isoformat(),
            "node": node,
            "running": running,
            "stopped": stopped,
            "total": len(guests),
            "active_tasks": len(active_tasks),
            "tasks": tasks[:10],
            "guests": guest_lines,
        }

    def bulk_power(self, action: str, node: str | None = None) -> list[dict]:
        guests = self.all_guests()
        if node:
            guests = [g for g in guests if g.get("node") == node]

        results: list[dict] = []
        for g in guests:
            status = g.get("status", "")
            vmid = int(g["vmid"])
            n = g["node"]
            is_qemu = g.get("type") == "qemu"

            try:
                if action == "start" and status != "running":
                    fn = self.vm_start if is_qemu else self.ct_start
                    upid = fn(n, vmid)
                    results.append({"vmid": vmid, "name": g.get("name"), "ok": True, "upid": upid})
                elif action == "stop" and status == "running":
                    fn = self.vm_stop if is_qemu else self.ct_stop
                    upid = fn(n, vmid)
                    results.append({"vmid": vmid, "name": g.get("name"), "ok": True, "upid": upid})
                elif action == "shutdown" and status == "running":
                    fn = self.vm_shutdown if is_qemu else self.ct_shutdown
                    upid = fn(n, vmid)
                    results.append({"vmid": vmid, "name": g.get("name"), "ok": True, "upid": upid})
            except Exception as e:
                results.append({"vmid": vmid, "name": g.get("name"), "ok": False, "error": str(e)})

        return results
