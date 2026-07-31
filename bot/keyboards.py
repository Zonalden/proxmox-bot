from __future__ import annotations

import json
from typing import Any

from vkbottle import Callback, Keyboard, Text


def _payload(action: str, **kwargs: Any) -> str:
    data = {"a": action, **kwargs}
    return json.dumps(data, ensure_ascii=False)


def main_menu() -> str:
    kb = (
        Keyboard(inline=True)
        .add(Callback("🖥 Ноды", payload=_payload("nodes")))
        .add(Callback("📋 Все ВМ/CT", payload=_payload("all_guests")))
        .row()
        .add(Callback("⚙️ Задачи", payload=_payload("tasks")))
        .add(Callback("🌐 Кластер", payload=_payload("cluster")))
        .row()
        .add(Callback("💻 Терминал", payload=_payload("terminal_list")))
        .add(Callback("📡 Live", payload=_payload("monitor_menu")))
        .add(Callback("➕ Создать", payload=_payload("create_menu")))
        .row()
        .add(Callback("🔄 Обновить", payload=_payload("refresh")))
    )
    return kb.get_json()


def nodes_menu(nodes: list[str]) -> str:
    kb = Keyboard(inline=True)
    for i, node in enumerate(nodes):
        if i and i % 2 == 0:
            kb.row()
        kb.add(Callback(f"📍 {node}", payload=_payload("node", n=node)))
    kb.row().add(Callback("◀️ Назад", payload=_payload("menu")))
    return kb.get_json()


def node_menu(node: str) -> str:
    kb = (
        Keyboard(inline=True)
        .add(Callback("🖥 ВМ (QEMU)", payload=_payload("vms", n=node)))
        .add(Callback("📦 CT (LXC)", payload=_payload("cts", n=node)))
        .row()
        .add(Callback("💾 Хранилища", payload=_payload("storages", n=node)))
        .add(Callback("⚙️ Задачи", payload=_payload("node_tasks", n=node)))
        .row()
        .add(Callback("📊 Статус", payload=_payload("node_status", n=node)))
        .add(Callback("🔧 Сервисы", payload=_payload("node_services", n=node)))
        .row()
        .add(Callback("➕ CT", payload=_payload("create_ct", n=node)))
        .add(Callback("➕ ВМ", payload=_payload("create_vm", n=node)))
        .row()
        .add(Callback("◀️ Ноды", payload=_payload("nodes")))
        .add(Callback("🏠 Меню", payload=_payload("menu")))
    )
    return kb.get_json()


def guests_menu(guests: list[dict], back_action: str, back_label: str = "◀️ Назад", **extra) -> str:
    kb = Keyboard(inline=True)
    for i, g in enumerate(guests[:20]):
        if i and i % 2 == 0:
            kb.row()
        icon = "🟢" if g.get("status") == "running" else "🔴"
        kind = "VM" if g.get("type") == "qemu" else "CT"
        label = f"{icon} {g['vmid']} {kind}"
        name = g.get("name", "")
        if name:
            label = f"{icon} {name[:12]}"
        payload_data = {"vmid": g["vmid"], "n": g["node"], "t": g["type"], **extra}
        kb.add(Callback(label, payload=_payload("guest", **payload_data)))
    if len(guests) > 20:
        kb.row().add(
            Callback(
                f"➡️ Ещё ({len(guests) - 20})",
                payload=_payload(back_action, offset=20, **extra),
            )
        )
    kb.row().add(Callback(back_label, payload=_payload(back_action, **{k: v for k, v in extra.items() if k != "offset"})))
    return kb.get_json()


def guest_menu(node: str, vmid: int, guest_type: str, status: str) -> str:
    is_running = status == "running"
    is_qemu = guest_type == "qemu"
    kb = Keyboard(inline=True)

    if not is_running:
        kb.add(Callback("▶️ Старт", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="start")))
    else:
        kb.add(Callback("⏹ Стоп", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="stop")))
        kb.add(Callback("🔌 Shutdown", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="shutdown")))
        kb.row()
        kb.add(Callback("🔄 Reboot", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="reboot")))
        if is_qemu:
            kb.add(Callback("⚡ Reset", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="reset")))
            kb.row()
            kb.add(Callback("💤 Suspend", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="suspend")))
        else:
            kb.add(Callback("💤 Suspend", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="suspend")))

    if status == "paused":
        kb.row().add(Callback("▶️ Resume", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="resume")))

    kb.row()
    kb.add(Callback("🌐 Сеть", payload=_payload("guest_network", n=node, vmid=vmid, t=guest_type)))
    kb.add(Callback("📝 Заметки", payload=_payload("guest_notes", n=node, vmid=vmid, t=guest_type)))
    kb.row()
    kb.add(Callback("📸 Снапшоты", payload=_payload("snapshots", n=node, vmid=vmid, t=guest_type)))
    kb.add(Callback("💿 Бэкапы", payload=_payload("backups", n=node, vmid=vmid, t=guest_type)))
    kb.row()
    kb.add(Callback("🔄 Обновить", payload=_payload("guest", n=node, vmid=vmid, t=guest_type)))
    kb.add(Callback("◀️ Назад", payload=_payload("vms" if is_qemu else "cts", n=node)))
    return kb.get_json()


def snapshots_menu(node: str, vmid: int, guest_type: str, snapshots: list[dict]) -> str:
    kb = Keyboard(inline=True)
    for snap in snapshots:
        if snap.get("name") == "current":
            continue
        name = snap["name"]
        kb.row()
        kb.add(
            Callback(
                f"↩️ {name[:20]}",
                payload=_payload("snap_rollback", n=node, vmid=vmid, t=guest_type, s=name),
            )
        )
        kb.add(
            Callback(
                "🗑",
                payload=_payload("snap_delete", n=node, vmid=vmid, t=guest_type, s=name),
            )
        )
    kb.row()
    kb.add(Callback("➕ Создать", payload=_payload("snap_create", n=node, vmid=vmid, t=guest_type)))
    kb.add(Callback("◀️ Назад", payload=_payload("guest", n=node, vmid=vmid, t=guest_type)))
    return kb.get_json()


def confirm_menu(action: str, **kwargs: Any) -> str:
    kb = (
        Keyboard(inline=True)
        .add(Callback("✅ Да", payload=_payload(f"confirm_{action}", **kwargs, yes=1)))
        .add(Callback("❌ Нет", payload=_payload("guest", **{k: v for k, v in kwargs.items() if k in ("n", "vmid", "t")})))
    )
    return kb.get_json()


def back_menu(action: str = "menu", **kwargs: Any) -> str:
    kb = Keyboard(inline=True).add(Callback("◀️ Назад", payload=_payload(action, **kwargs)))
    return kb.get_json()


def cancel_keyboard() -> str:
    return Keyboard(one_time=True).add(Text("❌ Отмена")).get_json()


def terminal_targets_menu(targets: list[dict]) -> str:
    kb = Keyboard(inline=True)
    for t in targets[:20]:
        kb.row()
        payload_data: dict[str, Any] = {
            "k": t["kind"],
            "n": t["node"],
            "name": t["name"],
        }
        if t.get("vmid") is not None:
            payload_data["vmid"] = t["vmid"]
        kb.add(Callback(t["label"][:40], payload=_payload("terminal_open", **payload_data)))
    kb.row().add(Callback("◀️ Меню", payload=_payload("menu")))
    return kb.get_json()


def terminal_session_menu(kind: str, node: str, vmid: int | None, name: str, status: str = "") -> str:
    kb = Keyboard(inline=True)

    if kind == "node":
        kb.add(Callback("📊 Статус", payload=_payload("node_status", n=node)))
        kb.add(Callback("🖥 ВМ", payload=_payload("vms", n=node)))
        kb.row()
        kb.add(Callback("📦 CT", payload=_payload("cts", n=node)))
        kb.add(Callback("💾 Хранилища", payload=_payload("storages", n=node)))
        kb.row()
        kb.add(Callback("◀️ Нода", payload=_payload("node", n=node)))
    elif kind in ("lxc", "qemu"):
        guest_type = "lxc" if kind == "lxc" else "qemu"
        kb.add(Callback("📋 Инфо", payload=_payload("guest", n=node, vmid=vmid, t=guest_type)))
        if status == "running":
            kb.add(Callback("⏹ Стоп", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="stop")))
        else:
            kb.add(Callback("▶️ Старт", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="start")))
        kb.row()
        kb.add(Callback("📸 Снапшоты", payload=_payload("snapshots", n=node, vmid=vmid, t=guest_type)))
        kb.add(Callback("🔄 Reboot", payload=_payload("power", n=node, vmid=vmid, t=guest_type, p="reboot")))

    kb.row().add(Callback("🚪 Закрыть терминал", payload=_payload("terminal_close")))
    kb.add(Callback("🏠 Меню", payload=_payload("menu")))
    return kb.get_json()


def monitor_menu(nodes: list[str]) -> str:
    kb = (
        Keyboard(inline=True)
        .add(Callback("📡 Весь кластер", payload=_payload("monitor_start", scope="cluster")))
        .row()
    )
    for node in nodes[:10]:
        kb.row().add(Callback(f"📍 {node}", payload=_payload("monitor_start", scope="node", n=node)))
    kb.row().add(Callback("◀️ Меню", payload=_payload("menu")))
    return kb.get_json()


def live_monitor_menu(scope: str, node: str | None = None) -> str:
    extra = {"scope": scope}
    if node:
        extra["n"] = node
    kb = (
        Keyboard(inline=True)
        .add(Callback("▶️ Старт все", payload=_payload("bulk_start", **extra)))
        .add(Callback("⏹ Стоп все", payload=_payload("bulk_stop", **extra)))
        .row()
        .add(Callback("🔌 Shutdown все", payload=_payload("bulk_shutdown", **extra)))
        .add(Callback("🔄 Сейчас", payload=_payload("monitor_refresh", **extra)))
        .row()
        .add(Callback("🚪 Стоп монитор", payload=_payload("monitor_stop")))
        .add(Callback("🏠 Меню", payload=_payload("menu")))
    )
    return kb.get_json()


def bulk_confirm_menu(action: str, scope: str, node: str | None = None) -> str:
    extra: dict[str, Any] = {"scope": scope, "bulk": action}
    if node:
        extra["n"] = node
    kb = (
        Keyboard(inline=True)
        .add(Callback("✅ Да", payload=_payload(f"confirm_bulk_{action}", **extra)))
        .add(Callback("❌ Нет", payload=_payload("monitor_refresh", **extra)))
    )
    return kb.get_json()


def create_menu(nodes: list[str]) -> str:
    kb = Keyboard(inline=True)
    for node in nodes[:10]:
        kb.row()
        kb.add(Callback(f"📦 CT на {node}", payload=_payload("create_ct", n=node)))
        kb.add(Callback(f"🖥 ВМ на {node}", payload=_payload("create_vm", n=node)))
    kb.row().add(Callback("◀️ Меню", payload=_payload("menu")))
    return kb.get_json()


def templates_menu(templates: list[dict], node: str, guest_kind: str) -> str:
    kb = Keyboard(inline=True)
    for t in templates[:15]:
        volid = t.get("volid", "")
        label = volid.split("/")[-1][:30]
        storage = t.get("storage", "")
        kb.row().add(
            Callback(
                label,
                payload=_payload(
                    "create_pick_template",
                    n=node,
                    k=guest_kind,
                    tmpl=volid,
                    st=storage,
                ),
            )
        )
    kb.row().add(Callback("◀️ Назад", payload=_payload("node", n=node)))
    return kb.get_json()


def notes_menu(node: str, vmid: int, guest_type: str) -> str:
    kb = (
        Keyboard(inline=True)
        .add(Callback("✏️ Добавить", payload=_payload("note_edit", n=node, vmid=vmid, t=guest_type)))
        .add(Callback("🗑 Очистить", payload=_payload("note_clear", n=node, vmid=vmid, t=guest_type)))
        .row()
        .add(Callback("◀️ Назад", payload=_payload("guest", n=node, vmid=vmid, t=guest_type)))
    )
    return kb.get_json()
