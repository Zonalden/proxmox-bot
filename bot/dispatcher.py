from __future__ import annotations

import time
from typing import Any

from bot import formatters as fmt
from bot.keyboards import (
    back_menu,
    confirm_menu,
    create_menu,
    guest_menu,
    guests_menu,
    main_menu,
    node_menu,
    nodes_menu,
    notes_menu,
    snapshots_menu,
    templates_menu,
    terminal_session_menu,
    terminal_targets_menu,
    monitor_menu,
    live_monitor_menu,
    bulk_confirm_menu,
)
from bot.notes import get_note, set_note
from proxmox.client import ProxmoxClient


class ProxmoxDispatcher:
    """Общая логика управления Proxmox для VK и Telegram."""

    def __init__(self, pve: ProxmoxClient):
        self.pve = pve
        self._pending: dict[str, dict[str, Any]] = {}
        self._terminal_sessions: dict[str, dict[str, Any]] = {}

    def _user_key(self, platform: str, user_id: int) -> str:
        return f"{platform}:{user_id}"

    def get_terminal_session(self, platform: str, user_id: int) -> dict[str, Any] | None:
        return self._terminal_sessions.get(self._user_key(platform, user_id))

    def close_terminal(self, platform: str, user_id: int) -> None:
        self._terminal_sessions.pop(self._user_key(platform, user_id), None)

    def open_terminal(self, platform: str, user_id: int, target: dict[str, Any]) -> None:
        self._terminal_sessions[self._user_key(platform, user_id)] = target

    def set_pending(self, platform: str, user_id: int, data: dict[str, Any]) -> None:
        self._pending[self._user_key(platform, user_id)] = data

    def pop_pending(self, platform: str, user_id: int) -> dict[str, Any] | None:
        return self._pending.pop(self._user_key(platform, user_id), None)

    def get_pending(self, platform: str, user_id: int) -> dict[str, Any] | None:
        return self._pending.get(self._user_key(platform, user_id))

    def dispatch(self, action: str, p: dict, platform: str, user_id: int) -> tuple[str, str]:
        if action in ("menu", "refresh"):
            return fmt.format_main_menu(), main_menu()

        if action == "cluster":
            return fmt.format_cluster(self.pve.cluster_status()), back_menu()

        if action == "nodes":
            nodes = self.pve.nodes()
            return fmt.format_nodes(nodes), nodes_menu([n["node"] for n in nodes])

        if action == "all_guests":
            guests = self.pve.all_guests()
            guests.sort(key=lambda g: (g.get("node", ""), g["vmid"]))
            return (
                fmt.format_guests_list(guests, "📋 Все ВМ и контейнеры"),
                guests_menu(guests, "menu", back_label="🏠 Меню"),
            )

        if action == "node":
            node = p["n"]
            return f"Нода: {node}\nВыберите раздел:", node_menu(node)

        if action == "node_status":
            node = p["n"]
            status = self.pve.node_status(node)
            version = self.pve.node_version(node)
            return fmt.format_node_status(node, status, version), back_menu("node", n=node)

        if action == "node_services":
            node = p["n"]
            return fmt.format_node_services(self.pve.node_services(node)), back_menu("node", n=node)

        if action == "storages":
            node = p["n"]
            return fmt.format_storages(self.pve.node_storages(node), node), back_menu("node", n=node)

        if action == "tasks":
            return fmt.format_tasks(self.pve.cluster_tasks()), back_menu()

        if action == "node_tasks":
            node = p["n"]
            return (
                fmt.format_tasks(self.pve.node_tasks(node), f"⚙️ Задачи ({node})"),
                back_menu("node", n=node),
            )

        if action == "vms":
            node = p["n"]
            guests = [{**vm, "node": node, "type": "qemu"} for vm in self.pve.vms(node)]
            return (
                fmt.format_guests_list(guests, f"🖥 ВМ на {node}"),
                guests_menu(guests, "node", back_label="◀️ Нода", n=node),
            )

        if action == "cts":
            node = p["n"]
            guests = [{**ct, "node": node, "type": "lxc"} for ct in self.pve.containers(node)]
            return (
                fmt.format_guests_list(guests, f"📦 CT на {node}"),
                guests_menu(guests, "node", back_label="◀️ Нода", n=node),
            )

        if action == "guest":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            status, config, extra = self.pve.guest_full_detail(node, vmid, guest_type)
            note = get_note(node, vmid, guest_type)
            return (
                fmt.format_guest_detail(node, vmid, guest_type, status, config, extra, note),
                guest_menu(node, vmid, guest_type, status.get("status", "")),
            )

        if action == "guest_network":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            status, config, extra = self.pve.guest_full_detail(node, vmid, guest_type)
            network = extra.get("network", {})
            return (
                fmt.format_guest_network(node, vmid, network, config),
                back_menu("guest", n=node, vmid=vmid, t=guest_type),
            )

        if action == "guest_notes":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            note = get_note(node, vmid, guest_type)
            return (
                fmt.format_guest_notes(node, vmid, note),
                notes_menu(node, vmid, guest_type),
            )

        if action == "note_edit":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            self.set_pending(
                platform,
                user_id,
                {"action": "note_edit", "n": node, "vmid": vmid, "t": guest_type},
            )
            return "Отправьте текст заметки (что нужно сделать):", "cancel"

        if action == "note_clear":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            set_note(node, vmid, guest_type, "")
            return (
                fmt.format_guest_notes(node, vmid, ""),
                notes_menu(node, vmid, guest_type),
            )

        if action == "create_menu":
            nodes = [n["node"] for n in self.pve.nodes()]
            return "➕ Создание ВМ / контейнера\n\nВыберите ноду:", create_menu(nodes)

        if action == "create_ct":
            node = p["n"]
            vztmpls = [
                t for t in self.pve.list_templates(node) if "vztmpl" in str(t.get("volid", ""))
            ]
            if vztmpls:
                return "Выберите шаблон OS для контейнера:", templates_menu(vztmpls, node, "lxc")
            self.set_pending(
                platform,
                user_id,
                {"action": "create_ct", "n": node, "step": "ostemplate"},
            )
            return (
                "Введите путь к шаблону (напр. local:vztmpl/debian-12-standard_...tar.zst):",
                "cancel",
            )

        if action == "create_vm":
            node = p["n"]
            self.set_pending(
                platform,
                user_id,
                {"action": "create_vm", "n": node, "step": "name"},
            )
            return "Введите имя новой ВМ:", "cancel"

        if action == "create_pick_template":
            node = p["n"]
            self.set_pending(
                platform,
                user_id,
                {
                    "action": "create_ct",
                    "n": node,
                    "tmpl": p["tmpl"],
                    "st": p["st"],
                    "step": "hostname",
                },
            )
            return "Введите hostname контейнера:", "cancel"

        if action == "power":
            return self._handle_power(p, confirm=False)

        if action.startswith("confirm_"):
            real_action = action.replace("confirm_", "")
            if real_action == "power":
                return self._handle_power(p, confirm=True)
            if real_action == "snap_delete":
                return self._handle_snap_delete(p, confirm=True)
            if real_action == "snap_rollback":
                return self._handle_snap_rollback(p, confirm=True)

        if action == "snap_delete":
            return self._handle_snap_delete(p, confirm=False)

        if action == "snap_rollback":
            return self._handle_snap_rollback(p, confirm=False)

        if action == "snapshots":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            snaps = (
                self.pve.vm_snapshots(node, vmid)
                if guest_type == "qemu"
                else self.pve.ct_snapshots(node, vmid)
            )
            return fmt.format_snapshots(snaps, vmid), snapshots_menu(node, vmid, guest_type, snaps)

        if action == "snap_create":
            self.set_pending(
                platform,
                user_id,
                {"action": "snap_create", "n": p["n"], "vmid": int(p["vmid"]), "t": p["t"]},
            )
            return "Введите имя снапшота (латиница, без пробелов):", "cancel"

        if action == "backups":
            node = p["n"]
            vmid = int(p["vmid"])
            guest_type = p["t"]
            return (
                fmt.format_backups(self.pve.vm_backups(node, vmid), vmid),
                back_menu("guest", n=node, vmid=vmid, t=guest_type),
            )

        if action == "terminal_list":
            targets = self.pve.terminal_targets()
            return fmt.format_terminal_targets(targets), terminal_targets_menu(targets)

        if action == "terminal_open":
            target = {
                "kind": p["k"],
                "node": p["n"],
                "vmid": int(p["vmid"]) if p.get("vmid") not in (None, "", "None") else None,
                "name": p.get("name", p["n"]),
            }
            self.open_terminal(platform, user_id, target)
            status = ""
            if target["kind"] in ("lxc", "qemu") and target["vmid"]:
                try:
                    if target["kind"] == "lxc":
                        st = self.pve.ct_status(target["node"], target["vmid"])
                    else:
                        st = self.pve.vm_status(target["node"], target["vmid"])
                    status = st.get("status", "")
                except Exception:
                    pass
            return (
                fmt.format_terminal_open(target),
                terminal_session_menu(
                    target["kind"], target["node"], target["vmid"], target["name"], status
                ),
            )

        if action == "terminal_close":
            self.close_terminal(platform, user_id)
            return "🚪 Терминал закрыт", main_menu()

        if action == "monitor_menu":
            nodes = [n["node"] for n in self.pve.nodes()]
            return (
                "📡 Live Monitor\n\nВыберите что отслеживать в реальном времени.\n"
                "Бот будет присылать обновления при изменениях.",
                monitor_menu(nodes),
            )

        if action == "monitor_refresh":
            scope = p.get("scope", "cluster")
            node = p.get("n")
            snapshot = self.pve.live_snapshot(node if scope == "node" else None)
            return (
                fmt.format_live_monitor(snapshot, scope, node),
                live_monitor_menu(scope, node),
            )

        if action in ("bulk_start", "bulk_stop", "bulk_shutdown"):
            return self._handle_bulk(p, confirm=False)

        if action.startswith("confirm_bulk_"):
            bulk_action = action.replace("confirm_bulk_", "")
            return self._handle_bulk(p, confirm=True, bulk_action=bulk_action)

        return fmt.format_main_menu(), main_menu()

    def _scope_node(self, p: dict) -> tuple[str, str | None]:
        scope = p.get("scope", "cluster")
        node = p.get("n") if scope == "node" else None
        return scope, node

    def _handle_bulk(self, p: dict, confirm: bool, bulk_action: str | None = None) -> tuple[str, str]:
        action = bulk_action or p.get("bulk", p.get("a", "").replace("bulk_", ""))
        scope, node = self._scope_node(p)
        target = f"ноде {node}" if node else "всему кластеру"
        labels = {"start": "запустить все остановленные", "stop": "остановить все", "shutdown": "выключить все"}

        if not confirm:
            return (
                f"⚠️ Подтвердите: {labels.get(action, action)} на {target}?",
                bulk_confirm_menu(action, scope, node),
            )

        results = self.pve.bulk_power(action, node)
        snapshot = self.pve.live_snapshot(node if scope == "node" else None)
        text = fmt.format_bulk_result(action, results) + "\n\n" + fmt.format_live_monitor(snapshot, scope, node)
        return text, live_monitor_menu(scope, node)

    def handle_terminal_command(
        self, platform: str, user_id: int, command: str
    ) -> tuple[str, str] | None:
        session = self.get_terminal_session(platform, user_id)
        if not session:
            return None

        if command.strip().lower() in ("/exit", "exit", "выход"):
            self.close_terminal(platform, user_id)
            return "🚪 Терминал закрыт", main_menu()

        try:
            output = self.pve.execute_command(
                session["kind"],
                session["node"],
                command,
                session.get("vmid"),
            )
            text = fmt.format_terminal_output(command, output)
        except Exception as e:
            text = fmt.format_error(e)

        status = ""
        if session["kind"] in ("lxc", "qemu") and session.get("vmid"):
            try:
                if session["kind"] == "lxc":
                    st = self.pve.ct_status(session["node"], session["vmid"])
                else:
                    st = self.pve.vm_status(session["node"], session["vmid"])
                status = st.get("status", "")
            except Exception:
                pass

        return text, terminal_session_menu(
            session["kind"],
            session["node"],
            session.get("vmid"),
            session["name"],
            status,
        )

    def cmd_terminal(self, platform: str, user_id: int) -> tuple[str, str]:
        targets = self.pve.terminal_targets()
        return fmt.format_terminal_targets(targets), terminal_targets_menu(targets)

    def handle_snapshot_name(
        self, platform: str, user_id: int, name: str
    ) -> tuple[str, str] | None:
        pending = self.get_pending(platform, user_id)
        if not pending or pending.get("action") != "snap_create":
            return None

        node = pending["n"]
        vmid = pending["vmid"]
        guest_type = pending["t"]
        snap_name = name.replace(" ", "_")[:40]

        if guest_type == "qemu":
            self.pve.vm_snapshot_create(node, vmid, snap_name)
        else:
            self.pve.ct_snapshot_create(node, vmid, snap_name)

        self.pop_pending(platform, user_id)
        return (
            f"✅ Снапшот «{snap_name}» создаётся...",
            guest_menu(node, vmid, guest_type, "running"),
        )

    def handle_pending_text(
        self, platform: str, user_id: int, text: str
    ) -> tuple[str, str] | None:
        snap_result = self.handle_snapshot_name(platform, user_id, text)
        if snap_result:
            return snap_result

        pending = self.get_pending(platform, user_id)
        if not pending:
            return None

        action = pending.get("action")
        if action == "note_edit":
            node = pending["n"]
            vmid = pending["vmid"]
            guest_type = pending["t"]
            set_note(node, vmid, guest_type, text)
            self.pop_pending(platform, user_id)
            return (
                fmt.format_guest_notes(node, vmid, text.strip()),
                notes_menu(node, vmid, guest_type),
            )

        if action == "create_ct":
            return self._handle_create_ct_text(platform, user_id, text, pending)

        if action == "create_vm":
            return self._handle_create_vm_text(platform, user_id, text, pending)

        return None

    def _pick_storage(self, node: str) -> str | None:
        for storage in self.pve.node_storages(node):
            if not storage.get("enabled"):
                continue
            content = storage.get("content", "")
            if "images" in content or "rootdir" in content:
                return storage["storage"]
        return None

    def _handle_create_ct_text(
        self, platform: str, user_id: int, text: str, pending: dict[str, Any]
    ) -> tuple[str, str]:
        node = pending["n"]
        step = pending.get("step")

        if step == "ostemplate":
            volid = text.strip()
            storage = volid.split(":")[0] if ":" in volid else self._pick_storage(node)
            if not storage:
                self.pop_pending(platform, user_id)
                return "❌ Не найдено хранилище для контейнера", node_menu(node)
            pending["tmpl"] = volid
            pending["st"] = storage
            pending["step"] = "hostname"
            self.set_pending(platform, user_id, pending)
            return "Введите hostname контейнера:", "cancel"

        if step == "hostname":
            pending["hostname"] = text.strip()[:63]
            pending["step"] = "password"
            self.set_pending(platform, user_id, pending)
            return "Введите root-пароль контейнера:", "cancel"

        if step == "password":
            hostname = pending.get("hostname", f"ct-{node}")
            ostemplate = pending.get("tmpl", "")
            storage = pending.get("st") or self._pick_storage(node)
            password = text.strip()
            self.pop_pending(platform, user_id)

            if not ostemplate or not storage:
                return "❌ Не указан шаблон или хранилище", node_menu(node)

            try:
                vmid = self.pve.next_vmid()
                upid = self.pve.create_ct(
                    node, vmid, hostname, ostemplate, storage, password
                )
                return (
                    f"✅ CT {vmid} «{hostname}» создаётся на {node}\nTask: {upid}",
                    guest_menu(node, vmid, "lxc", "running"),
                )
            except Exception as e:
                return fmt.format_error(e), node_menu(node)

        return "❌ Неизвестный шаг создания CT", node_menu(node)

    def _handle_create_vm_text(
        self, platform: str, user_id: int, text: str, pending: dict[str, Any]
    ) -> tuple[str, str]:
        node = pending["n"]
        if pending.get("step") != "name":
            return "❌ Неизвестный шаг создания ВМ", node_menu(node)

        name = text.strip()[:63]
        storage = self._pick_storage(node)
        self.pop_pending(platform, user_id)

        if not storage:
            return "❌ Не найдено хранилище для диска ВМ", node_menu(node)

        try:
            vmid = self.pve.next_vmid()
            upid = self.pve.create_vm(node, vmid, name, storage)
            return (
                f"✅ ВМ {vmid} «{name}» создаётся на {node}\nTask: {upid}",
                guest_menu(node, vmid, "qemu", "stopped"),
            )
        except Exception as e:
            return fmt.format_error(e), node_menu(node)

    def _handle_power(self, p: dict, confirm: bool) -> tuple[str, str]:
        node = p["n"]
        vmid = int(p["vmid"])
        guest_type = p["t"]
        power = p["p"]
        labels = {
            "start": "запустить",
            "stop": "остановить (hard)",
            "shutdown": "выключить (soft)",
            "reboot": "перезагрузить",
            "reset": "сбросить (hard)",
            "suspend": "приостановить",
            "resume": "возобновить",
        }
        label = labels.get(power, power)

        if not confirm:
            return (
                f"⚠️ Подтвердите: {label} {guest_type.upper()} {vmid} на {node}?",
                confirm_menu("power", n=node, vmid=vmid, t=guest_type, p=power),
            )

        is_qemu = guest_type == "qemu"
        actions = {
            "start": self.pve.vm_start if is_qemu else self.pve.ct_start,
            "stop": self.pve.vm_stop if is_qemu else self.pve.ct_stop,
            "shutdown": self.pve.vm_shutdown if is_qemu else self.pve.ct_shutdown,
            "reboot": self.pve.vm_reboot if is_qemu else self.pve.ct_reboot,
            "reset": self.pve.vm_reset if is_qemu else None,
            "suspend": self.pve.vm_suspend if is_qemu else self.pve.ct_suspend,
            "resume": self.pve.vm_resume if is_qemu else self.pve.ct_resume,
        }
        fn = actions.get(power)
        if not fn:
            return "❌ Действие недоступно", guest_menu(node, vmid, guest_type, "running")

        upid = fn(node, vmid)
        time.sleep(1)
        status = self.pve.vm_status(node, vmid) if is_qemu else self.pve.ct_status(node, vmid)
        return (
            f"✅ Команда «{label}» отправлена\nTask: {upid}\nСтатус: {status.get('status', '?')}",
            guest_menu(node, vmid, guest_type, status.get("status", "")),
        )

    def _handle_snap_delete(self, p: dict, confirm: bool) -> tuple[str, str]:
        node, vmid, guest_type, snap = p["n"], int(p["vmid"]), p["t"], p["s"]
        if not confirm:
            return (
                f"⚠️ Удалить снапшот «{snap}»?",
                confirm_menu("snap_delete", n=node, vmid=vmid, t=guest_type, s=snap),
            )
        if guest_type == "qemu":
            self.pve.vm_snapshot_delete(node, vmid, snap)
        else:
            self.pve.ct_snapshot_delete(node, vmid, snap)
        snaps = (
            self.pve.vm_snapshots(node, vmid)
            if guest_type == "qemu"
            else self.pve.ct_snapshots(node, vmid)
        )
        return f"✅ Снапшот «{snap}» удалён", snapshots_menu(node, vmid, guest_type, snaps)

    def _handle_snap_rollback(self, p: dict, confirm: bool) -> tuple[str, str]:
        node, vmid, guest_type, snap = p["n"], int(p["vmid"]), p["t"], p["s"]
        if not confirm:
            return (
                f"⚠️ Откатить к снапшоту «{snap}»? Текущее состояние будет потеряно!",
                confirm_menu("snap_rollback", n=node, vmid=vmid, t=guest_type, s=snap),
            )
        if guest_type == "qemu":
            self.pve.vm_snapshot_rollback(node, vmid, snap)
        else:
            self.pve.ct_snapshot_rollback(node, vmid, snap)
        return f"✅ Откат к «{snap}» запущен", guest_menu(node, vmid, guest_type, "running")
