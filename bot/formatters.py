from __future__ import annotations

from datetime import datetime


def _bytes_human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} PB"


def _pct(used: float, total: float) -> str:
    if total <= 0:
        return "0%"
    return f"{used / total * 100:.1f}%"


def _status_icon(status: str) -> str:
    return {
        "running": "🟢",
        "stopped": "🔴",
        "paused": "🟡",
        "suspended": "🟡",
    }.get(status, "⚪")


def format_main_menu() -> str:
    return (
        "🖥 Proxmox Bot\n\n"
        "Управляйте кластером Proxmox из VK / Telegram:\n"
        "• Ноды, ВМ и контейнеры\n"
        "• Старт / стоп / reboot\n"
        "• Снапшоты и бэкапы\n"
        "• Терминал (/terminal)\n"
        "• Live-монитор (/monitor)\n"
        "• Создание ВМ и CT\n"
        "• IP, порты и заметки на гостях\n"
        "• Задачи и мониторинг\n\n"
        "Выберите действие:"
    )


def format_cluster(status: list[dict]) -> str:
    lines = ["🌐 Кластер Proxmox\n"]
    for item in status:
        t = item.get("type", "")
        name = item.get("name", item.get("id", "?"))
        if t == "cluster":
            lines.append(f"Кластер: {name}")
            if item.get("quorate") is not None:
                q = "✅ кворум" if item["quorate"] else "❌ нет кворума"
                lines.append(q)
        elif t == "node":
            icon = "🟢" if item.get("online") else "🔴"
            lines.append(f"{icon} Нода {name}")
    return "\n".join(lines)


def format_nodes(nodes: list[dict]) -> str:
    lines = ["🖥 Ноды кластера\n"]
    for n in nodes:
        icon = "🟢" if n.get("status") == "online" else "🔴"
        cpu = n.get("cpu", 0) * 100
        mem = n.get("mem", 0)
        maxmem = n.get("maxmem", 1)
        lines.append(
            f"{icon} {n['node']}\n"
            f"   CPU: {cpu:.1f}% | RAM: {_bytes_human(mem)}/{_bytes_human(maxmem)} ({_pct(mem, maxmem)})"
        )
    return "\n".join(lines)


def format_node_status(node: str, status: dict, version: dict) -> str:
    cpu = status.get("cpu", 0) * 100
    mem = status.get("memory", {})
    rootfs = status.get("rootfs", {})
    swap = status.get("swap", {})
    uptime = status.get("uptime", 0)
    hours = uptime // 3600
    days = hours // 24

    lines = [
        f"📊 Нода: {node}\n",
        f"PVE: {version.get('version', '?')} ({version.get('release', '')})",
        f"Uptime: {days}д {hours % 24}ч",
        f"CPU: {cpu:.1f}% ({status.get('cpuinfo', {}).get('cpus', '?')} ядер)",
        f"Load: {status.get('loadavg', ['?', '?', '?'])}",
        f"RAM: {_bytes_human(mem.get('used', 0))}/{_bytes_human(mem.get('total', 0))} ({_pct(mem.get('used', 0), mem.get('total', 1))})",
        f"Swap: {_bytes_human(swap.get('used', 0))}/{_bytes_human(swap.get('total', 0))}",
        f"Disk /: {_bytes_human(rootfs.get('used', 0))}/{_bytes_human(rootfs.get('total', 0))} ({_pct(rootfs.get('used', 0), rootfs.get('total', 1))})",
    ]
    return "\n".join(lines)


def format_node_services(services: list[dict]) -> str:
    lines = ["🔧 Сервисы ноды\n"]
    for s in services:
        icon = "🟢" if s.get("state") == "running" else "🔴"
        lines.append(f"{icon} {s.get('name', '?')}: {s.get('state', '?')}")
    return "\n".join(lines)


def format_guests_list(guests: list[dict], title: str) -> str:
    lines = [f"{title}\n"]
    running = sum(1 for g in guests if g.get("status") == "running")
    lines.append(f"Всего: {len(guests)} | Запущено: {running}\n")
    for g in guests[:20]:
        icon = _status_icon(g.get("status", ""))
        kind = "VM" if g.get("type") == "qemu" else "CT"
        name = g.get("name", f"{kind}-{g['vmid']}")
        cpu = g.get("cpu", 0) * 100
        mem = g.get("mem", 0)
        maxmem = g.get("maxmem", 1)
        lines.append(
            f"{icon} [{g['vmid']}] {name} @ {g.get('node', '?')}\n"
            f"   CPU {cpu:.0f}% | RAM {_bytes_human(mem)}/{_bytes_human(maxmem)}"
        )
    if len(guests) > 20:
        lines.append(f"\n... и ещё {len(guests) - 20}")
    return "\n".join(lines)


def _gib(n: float) -> str:
    return f"{n / (1024**3):.2f} ГиБ"


def format_guest_detail(
    node: str,
    vmid: int,
    guest_type: str,
    status: dict,
    config: dict,
    extra: dict | None = None,
    note: str = "",
) -> str:
    extra = extra or {}
    kind = "ВМ (QEMU)" if guest_type == "qemu" else "CT (LXC)"
    st = status.get("status", "unknown")
    icon = _status_icon(st)
    name = config.get("name") or config.get("hostname") or f"id-{vmid}"

    cpu_pct = status.get("cpu", 0) * 100
    if guest_type == "qemu":
        cores = int(config.get("cores", 1)) * int(config.get("sockets", 1))
    else:
        cores = int(config.get("cores", 1))

    mem_used = status.get("mem", 0)
    mem_max = status.get("maxmem", 1)
    mem_pct = (mem_used / mem_max * 100) if mem_max else 0
    host_mem = status.get("balloon", 0) or mem_used
    disk_max = status.get("maxdisk", 0)

    ha = extra.get("ha", "нет")
    network = extra.get("network", {})

    lines = [
        f"{icon} {kind}: {name}",
        "",
        f"ℹ️ Статус: {st}",
        f"💓 Состояние высокой доступности: {ha}",
        f"🏢 Узел: {node}",
        f"🧠 Использование процессора: {cpu_pct:.2f}% of {cores} CPU{'s' if cores != 1 else ''}",
        f"💾 Использование памяти: {mem_pct:.2f}% ({_gib(mem_used)} из {_gib(mem_max)})",
        f"💾 Использование памяти хоста: {_gib(host_mem)}",
        f"💿 Размер загрузочного диска: {_gib(disk_max)}",
    ]

    ips = network.get("ips", [])
    if ips:
        lines.append("")
        lines.append("🌐 IP:")
        for ip in ips[:5]:
            lines.append(f"  • {ip}")

    ports = network.get("ports", [])
    if ports:
        lines.append("")
        lines.append("🔓 Порты (firewall):")
        for p in ports[:8]:
            lines.append(f"  • {p}")

    if note:
        lines.append("")
        lines.append("📝 Заметка:")
        lines.append(note[:500])

    lines.append("")
    lines.append(f"ID: {vmid}")
    return "\n".join(lines)


def format_guest_network(node: str, vmid: int, network: dict, config: dict) -> str:
    lines = [f"🌐 Сеть CT/VM {vmid} @ {node}\n"]

    if network.get("nets"):
        lines.append("Интерфейсы:")
        for n in network["nets"]:
            lines.append(f"  • {n}")
        lines.append("")

    if network.get("ips"):
        lines.append("IP адреса:")
        for ip in network["ips"]:
            lines.append(f"  • {ip}")
    else:
        lines.append("IP: не назначен / DHCP")

    lines.append("")
    if network.get("ports"):
        lines.append("Порты (правила firewall):")
        for p in network["ports"]:
            lines.append(f"  • {p}")
    else:
        lines.append("Порты firewall: не настроены")
        lines.append("(добавьте в Proxmox → Firewall или укажите в заметке)")

    return "\n".join(lines)


def format_guest_notes(node: str, vmid: int, note: str) -> str:
    lines = [f"📝 Заметки — {vmid} @ {node}\n"]
    if note:
        lines.append(note)
    else:
        lines.append("Заметок нет. Нажмите «Добавить» или отправьте текст.")
    return "\n".join(lines)


def format_tasks(tasks: list[dict], title: str = "⚙️ Задачи") -> str:
    lines = [f"{title}\n"]
    if not tasks:
        lines.append("Нет активных задач")
        return "\n".join(lines)

    for t in tasks[:15]:
        st = t.get("status", "?")
        icon = {"running": "⏳", "OK": "✅", "stopped": "⏹"}.get(st, "❓")
        task_type = t.get("type", "?")
        user = t.get("user", "")
        pid = t.get("id", "")[:20]
        start = t.get("starttime", 0)
        start_str = datetime.fromtimestamp(start).strftime("%H:%M:%S") if start else "?"
        lines.append(f"{icon} {task_type} | {st}\n   {user} | {start_str}\n   {pid}")
    return "\n".join(lines)


def format_storages(storages: list[dict], node: str) -> str:
    lines = [f"💾 Хранилища ({node})\n"]
    for s in storages:
        icon = "🟢" if s.get("enabled") else "🔴"
        total = s.get("total", 0)
        used = s.get("used", 0)
        lines.append(
            f"{icon} {s.get('storage', '?')} [{s.get('type', '?')}]\n"
            f"   {s.get('content', '')}\n"
            f"   {_bytes_human(used)}/{_bytes_human(total)} ({_pct(used, total)})"
        )
    return "\n".join(lines)


def format_snapshots(snapshots: list[dict], vmid: int) -> str:
    lines = [f"📸 Снапшоты VM/CT {vmid}\n"]
    if not snapshots:
        lines.append("Снапшотов нет")
        return "\n".join(lines)
    for s in snapshots:
        if s.get("name") == "current":
            continue
        lines.append(
            f"• {s['name']}\n"
            f"  {s.get('description') or '—'} | {s.get('snaptime', '')}"
        )
    return "\n".join(lines)


def format_backups(backups: list[dict], vmid: int) -> str:
    lines = [f"💿 Бэкапы VM/CT {vmid}\n"]
    if not backups:
        lines.append("Бэкапы не найдены")
        return "\n".join(lines)
    for b in backups:
        size = b.get("size", 0)
        ctime = b.get("ctime", 0)
        dt = datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M") if ctime else "?"
        lines.append(f"• {b.get('volid', '?')}\n  {dt} | {_bytes_human(size)}")
    return "\n".join(lines)


def format_error(err: Exception) -> str:
    return f"❌ Ошибка: {err}"


def format_terminal_targets(targets: list[dict]) -> str:
    lines = ["💻 Терминал — выберите сервис:\n"]
    if not targets:
        lines.append("Нет доступных целей (нужны запущенные CT/VM с guest-agent)")
        return "\n".join(lines)
    for t in targets:
        lines.append(f"• {t['label']}")
    lines.append("\nПосле выбора отправляйте команды текстом.")
    lines.append("Закрыть: /exit или кнопка «Закрыть терминал»")
    return "\n".join(lines)


def format_terminal_open(target: dict) -> str:
    kind_labels = {"node": "Нода Proxmox", "lxc": "LXC контейнер", "qemu": "QEMU ВМ"}
    kind = kind_labels.get(target["kind"], target["kind"])
    name = target["name"]
    node = target["node"]
    vmid = target.get("vmid")
    vmid_line = f" | ID: {vmid}" if vmid else ""
    return (
        f"💻 Терминал открыт\n\n"
        f"{kind}: {name}\n"
        f"Нода: {node}{vmid_line}\n\n"
        f"Отправляйте команды — бот вернёт вывод.\n"
        f"/exit — закрыть терминал"
    )


def format_terminal_output(command: str, output: str, max_len: int = 3500) -> str:
    text = output or "(нет вывода)"
    if len(text) > max_len:
        text = text[: max_len - 20] + "\n... (обрезано)"
    return f"$ {command}\n\n{text}"


def format_live_monitor(snapshot: dict, scope: str, node: str | None) -> str:
    ts = snapshot.get("time", "")
    if ts:
        try:
            ts = datetime.fromisoformat(ts).strftime("%H:%M:%S")
        except ValueError:
            pass

    title = f"📡 Live Monitor — {node}" if scope == "node" and node else "📡 Live Monitor — кластер"
    lines = [
        title,
        f"Обновлено: {ts}",
        "",
        f"🟢 {snapshot['running']} запущено | 🔴 {snapshot['stopped']} остановлено | всего {snapshot['total']}",
        f"⏳ Активных задач: {snapshot['active_tasks']}",
        "",
    ]

    if snapshot.get("tasks"):
        lines.append("Задачи:")
        for t in snapshot["tasks"][:8]:
            icon = {"running": "⏳", "OK": "✅", "stopped": "⏹"}.get(t.get("status", ""), "❓")
            lines.append(f"{icon} {t.get('type', '?')} — {t.get('status', '?')}")
        lines.append("")

    if snapshot.get("guests"):
        lines.append("ВМ / CT:")
        for g in snapshot["guests"]:
            icon = _status_icon(g.get("status", ""))
            cpu = g.get("cpu", 0)
            lines.append(
                f"{icon} [{g['vmid']}] {g['name']} @ {g['node']} — CPU {cpu:.0f}%"
            )

    lines.append("\nАвтообновление каждые 5 сек.")
    return "\n".join(lines)


def format_bulk_result(action: str, results: list[dict]) -> str:
    labels = {"start": "запуск", "stop": "остановка", "shutdown": "выключение"}
    ok = sum(1 for r in results if r.get("ok"))
    fail = len(results) - ok
    lines = [f"✅ Массовый {labels.get(action, action)}: {ok} OK, {fail} ошибок\n"]
    for r in results[:20]:
        if r.get("ok"):
            lines.append(f"✅ {r.get('name', r['vmid'])}")
        else:
            lines.append(f"❌ {r.get('name', r['vmid'])}: {r.get('error', '?')}")
    if len(results) > 20:
        lines.append(f"... и ещё {len(results) - 20}")
    return "\n".join(lines)
