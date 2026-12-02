#!/usr/bin/env python3
"""Generate item and fluid Lua hashmaps from their CSV dumps."""

import argparse
import csv
import re
from pathlib import Path
from typing import Callable


_LUA_ESCAPES = {
    "\\": r"\\",
    '"': r"\"",
    "\a": r"\a",
    "\b": r"\b",
    "\f": r"\f",
    "\n": r"\n",
    "\r": r"\r",
    "\t": r"\t",
    "\v": r"\v",
}
_LUA_UNESCAPES = {escape[1:]: character for character, escape in _LUA_ESCAPES.items()}
_LUA_ENTRY_PATTERN = re.compile(
    r'^\s*\[(?P<key>"(?:\\.|[^"\\])*")\]\s*=\s*'
    r'(?P<value>"(?:\\.|[^"\\])*"),\s*$'
)


def lua_string(value: str) -> str:
    """Return value as a quoted Lua string literal."""
    escaped = []
    for character in value:
        if character in _LUA_ESCAPES:
            escaped.append(_LUA_ESCAPES[character])
        elif ord(character) < 32 or ord(character) == 127:
            escaped.append(f"\\{ord(character):03d}")
        else:
            escaped.append(character)
    return '"' + "".join(escaped) + '"'


def parse_lua_string(value: str, line_number: int) -> str:
    """Decode the string literal subset written by lua_string."""
    if len(value) < 2 or value[0] != '"' or value[-1] != '"':
        raise ValueError(f"Invalid Lua string on line {line_number}")

    decoded = []
    position = 1
    while position < len(value) - 1:
        character = value[position]
        if character != "\\":
            decoded.append(character)
            position += 1
            continue

        position += 1
        if position >= len(value) - 1:
            raise ValueError(f"Invalid Lua escape on line {line_number}")

        escape = value[position]
        if "0" <= escape <= "9":
            end = position
            while (
                end < len(value) - 1
                and end - position < 3
                and "0" <= value[end] <= "9"
            ):
                end += 1
            digits = value[position:end]
            codepoint = int(digits, 10)
            if codepoint > 255:
                raise ValueError(f"Invalid Lua decimal escape on line {line_number}")
            decoded.append(chr(codepoint))
            position += len(digits)
        else:
            try:
                decoded.append(_LUA_UNESCAPES[escape])
            except KeyError as error:
                raise ValueError(
                    f"Unsupported Lua escape on line {line_number}"
                ) from error
            position += 1

    return "".join(decoded)


def read_lua_hashmap(input_path: Path) -> dict[str, str]:
    """Read an existing hashmap written by this script, if present."""
    if not input_path.exists():
        return {}

    lines = input_path.read_text(encoding="utf-8-sig").splitlines()
    if len(lines) < 2 or lines[0].strip() != "return {" or lines[-1].strip() != "}":
        raise ValueError(f"{input_path} is not a generated Lua hashmap")

    hashmap = {}
    for line_number, line in enumerate(lines[1:-1], start=2):
        match = _LUA_ENTRY_PATTERN.fullmatch(line)
        if match is None:
            raise ValueError(f"Invalid Lua hashmap entry on line {line_number}")

        key = parse_lua_string(match.group("key"), line_number)
        value = parse_lua_string(match.group("value"), line_number)
        if key in hashmap:
            raise ValueError(f"Duplicate Lua hashmap key on line {line_number}")
        hashmap[key] = value
    return hashmap


def conflict_prefill(
    conflicts: dict[str, list[str]],
    previous_names: dict[str, str],
) -> dict[str, tuple[str, str]]:
    """Map saved values to dropdown or custom fields, leaving new conflicts blank."""
    prefill = {}
    for key, candidates in conflicts.items():
        previous_name = previous_names.get(key, "")
        if previous_name in candidates:
            prefill[key] = (previous_name, "")
        elif previous_name:
            prefill[key] = ("", previous_name)
        else:
            prefill[key] = ("", "")
    return prefill


def read_csv_names(
    input_path: Path,
    key_columns: tuple[str, ...],
    name_column: str,
) -> tuple[dict[str, list[str]], int]:
    """Group distinct names from a CSV by the selected key columns."""
    names_by_key: dict[str, list[str]] = {}
    seen_names: dict[str, set[str]] = {}
    row_count = 0

    with input_path.open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        required_columns = set(key_columns) | {name_column}
        missing_columns = required_columns.difference(reader.fieldnames or [])
        if missing_columns:
            raise ValueError(
                "CSV is missing required columns: "
                + ", ".join(sorted(missing_columns))
            )

        for row_number, row in enumerate(reader, start=2):
            key_parts = tuple(row[column] for column in key_columns)
            name = row[name_column]
            if any(not part for part in key_parts) or name is None:
                raise ValueError(f"CSV row {row_number} has a missing required value")

            key = ":".join(part for part in key_parts if part is not None)
            names = seen_names.setdefault(key, set())
            if name not in names:
                names.add(name)
                names_by_key.setdefault(key, []).append(name)
            row_count += 1

    return names_by_key, row_count


def read_items(input_path: Path) -> tuple[dict[str, list[str]], int]:
    """Read item names keyed by item ID and metadata."""
    return read_csv_names(input_path, ("Item ID", "Item meta"), "Display Name")


def read_fluids(input_path: Path) -> tuple[dict[str, list[str]], int]:
    """Read localized fluid names keyed by fluid name."""
    return read_csv_names(input_path, ("Name",), "Localized Name")


def resolve_conflicts(
    conflicts: dict[str, list[str]],
    previous_names: dict[str, str] | None = None,
    subject: str = "item",
) -> dict[str, str] | None:
    """Collect conflict choices in a searchable list with a focused editor."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    title = subject.title()
    root.title(f"Choose {title} Names")
    root.geometry("1120x720")
    root.minsize(850, 560)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(2, weight=1)

    ttk.Label(
        root,
        text=(
            f"Choose a name for each conflicting {subject} key. Search by key or name, "
            "then select a candidate or enter your own."
        ),
    ).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 8))

    filter_bar = ttk.Frame(root)
    filter_bar.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
    filter_bar.columnconfigure(0, weight=1)
    search_var = tk.StringVar()
    search = ttk.Entry(filter_bar, textvariable=search_var)
    search.grid(row=0, column=0, sticky="ew")
    unresolved_only = tk.BooleanVar(value=False)
    ttk.Checkbutton(
        filter_bar,
        text="Show unresolved only",
        variable=unresolved_only,
    ).grid(row=0, column=1, sticky="e", padx=(12, 0))

    content = ttk.Frame(root)
    content.grid(row=2, column=0, sticky="nsew", padx=12)
    content.columnconfigure(0, weight=3)
    content.columnconfigure(1, weight=2)
    content.rowconfigure(0, weight=1)

    list_frame = ttk.Frame(content)
    list_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
    list_frame.columnconfigure(0, weight=1)
    list_frame.rowconfigure(0, weight=1)
    tree = ttk.Treeview(
        list_frame,
        columns=("status", "key", "options", "choice"),
        show="headings",
        selectmode="browse",
    )
    tree.heading("status", text="Status")
    tree.heading("key", text=f"{title} key")
    tree.heading("options", text="Names")
    tree.heading("choice", text="Selected name")
    tree.column("status", width=90, stretch=False)
    tree.column("key", width=100, stretch=False)
    tree.column("options", width=70, stretch=False, anchor="center")
    tree.column("choice", width=280, stretch=True)
    tree.grid(row=0, column=0, sticky="nsew")
    tree_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=tree_scroll.set)
    tree_scroll.grid(row=0, column=1, sticky="ns")

    editor = ttk.LabelFrame(content, text="Selected conflict")
    editor.grid(row=0, column=1, sticky="nsew")
    editor.columnconfigure(0, weight=1)
    editor.rowconfigure(1, weight=1)
    key_label = ttk.Label(editor, text="Select a conflict from the list", wraplength=360)
    key_label.grid(row=0, column=0, sticky="w", padx=10, pady=(10, 4))

    candidates_frame = ttk.Frame(editor)
    candidates_frame.grid(row=1, column=0, sticky="nsew", padx=10)
    candidates_frame.columnconfigure(0, weight=1)
    candidates_frame.rowconfigure(0, weight=1)
    candidates_list = tk.Listbox(candidates_frame, exportselection=False)
    candidates_list.grid(row=0, column=0, sticky="nsew")
    candidate_scroll = ttk.Scrollbar(
        candidates_frame, orient="vertical", command=candidates_list.yview
    )
    candidates_list.configure(yscrollcommand=candidate_scroll.set)
    candidate_scroll.grid(row=0, column=1, sticky="ns")

    ttk.Label(
        editor,
        text="Custom name (overrides the selected candidate):",
        wraplength=360,
    ).grid(row=2, column=0, sticky="w", padx=10, pady=(10, 4))
    custom_var = tk.StringVar()
    custom_entry = ttk.Entry(editor, textvariable=custom_var)
    custom_entry.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 10))

    result: dict[str, str] | None = None
    prefill = conflict_prefill(conflicts, previous_names or {})
    selections = {
        key: candidate or custom
        for key, (candidate, custom) in prefill.items()
        if candidate or custom
    }
    item_ids = {key: str(index) for index, key in enumerate(sorted(conflicts))}
    keys_by_id = {item_id: key for key, item_id in item_ids.items()}
    active_key: str | None = None
    loading_editor = False
    visible_keys: list[str] = []
    summary_var = tk.StringVar()
    summary = ttk.Label(root, textvariable=summary_var)
    summary.grid(row=3, column=0, sticky="w", padx=12, pady=(8, 0))

    def update_summary() -> None:
        unresolved = len(conflicts) - len(selections)
        summary_var.set(
            f"{len(conflicts)} conflicts | {unresolved} unresolved | "
            "Custom names override candidates."
        )
        save_button.configure(state="normal" if unresolved == 0 else "disabled")

    def current_choice() -> str | None:
        custom_name = custom_var.get()
        if custom_name.strip():
            return custom_name
        selected = candidates_list.curselection()
        if selected:
            return candidates_list.get(selected[0])
        return None

    def refresh_row(key: str) -> None:
        item_id = item_ids[key]
        if not tree.exists(item_id):
            return
        choice = selections.get(key)
        tree.item(
            item_id,
            values=(
                "Ready" if choice is not None else "Needs choice",
                key,
                len(conflicts[key]),
                choice or "",
            ),
        )

    def sync_active_choice(*args: object) -> None:
        del args
        if loading_editor or active_key is None:
            return
        choice = current_choice()
        if choice is None:
            selections.pop(active_key, None)
        else:
            selections[active_key] = choice
        refresh_row(active_key)
        update_summary()

    def load_editor(key: str | None) -> None:
        nonlocal active_key, loading_editor
        active_key = key
        loading_editor = True
        candidates_list.delete(0, tk.END)
        custom_var.set("")
        if key is None:
            key_label.configure(text="No conflicts match this filter")
            loading_editor = False
            update_summary()
            return

        key_label.configure(text=f"{title} key: {key}")
        for name in conflicts[key]:
            candidates_list.insert(tk.END, name)
        choice = selections.get(key, "")
        if choice in conflicts[key]:
            index = conflicts[key].index(choice)
            candidates_list.selection_set(index)
            candidates_list.see(index)
        elif choice:
            custom_var.set(choice)
        loading_editor = False
        update_summary()

    def refresh_list(*args: object) -> None:
        nonlocal visible_keys
        del args
        query = search_var.get().casefold().strip()
        only_unresolved = unresolved_only.get()
        visible_keys = [
            key
            for key in sorted(conflicts)
            if (not only_unresolved or key not in selections)
            and (
                not query
                or query in key.casefold()
                or any(query in name.casefold() for name in conflicts[key])
                or query in selections.get(key, "").casefold()
            )
        ]

        children = tree.get_children()
        if children:
            tree.delete(*children)
        for key in visible_keys:
            item_id = item_ids[key]
            tree.insert("", tk.END, iid=item_id)
            refresh_row(key)

        key = active_key if active_key in visible_keys else (
            visible_keys[0] if visible_keys else None
        )
        if key is not None:
            tree.selection_set(item_ids[key])
            tree.focus(item_ids[key])
            tree.see(item_ids[key])
        load_editor(key)

    def on_select(event: object) -> None:
        del event
        selected = tree.selection()
        if selected:
            key = keys_by_id[selected[0]]
            if key != active_key:
                load_editor(key)

    def save_selections() -> None:
        nonlocal result
        if len(selections) != len(conflicts):
            return
        result = selections
        root.destroy()

    buttons = ttk.Frame(root)
    buttons.grid(row=4, column=0, sticky="ew", padx=12, pady=12)
    buttons.columnconfigure(0, weight=1)
    navigation = ttk.Frame(buttons)
    navigation.grid(row=0, column=0, sticky="w")

    def move_to_unresolved(step: int) -> None:
        if not visible_keys:
            return
        start = visible_keys.index(active_key) if active_key in visible_keys else -1
        for offset in range(1, len(visible_keys) + 1):
            key = visible_keys[(start + step * offset) % len(visible_keys)]
            if key not in selections:
                tree.selection_set(item_ids[key])
                tree.focus(item_ids[key])
                tree.see(item_ids[key])
                load_editor(key)
                return

    ttk.Button(
        navigation, text="Previous unresolved", command=lambda: move_to_unresolved(-1)
    ).pack(side="left")
    ttk.Button(
        navigation, text="Next unresolved", command=lambda: move_to_unresolved(1)
    ).pack(side="left", padx=(6, 0))
    ttk.Button(buttons, text="Cancel", command=root.destroy).grid(
        row=0, column=1, padx=(0, 8)
    )
    save_button = ttk.Button(buttons, text="Save Lua", command=save_selections)
    save_button.grid(row=0, column=2)

    tree.bind("<<TreeviewSelect>>", on_select)
    candidates_list.bind("<<ListboxSelect>>", sync_active_choice)
    custom_var.trace_add("write", sync_active_choice)
    search_var.trace_add("write", refresh_list)
    unresolved_only.trace_add("write", refresh_list)
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    refresh_list()
    update_summary()
    search.focus_set()
    root.mainloop()
    return result


def write_lua(
    names_by_key: dict[str, list[str]],
    resolved_conflicts: dict[str, str],
    output_path: Path,
) -> None:
    """Write one string value per key in Lua table syntax."""
    for key, names in names_by_key.items():
        if len(names) != 1 and key not in resolved_conflicts:
            raise ValueError(f"No value was selected for {key}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as output:
        output.write("return {\n")
        for key, names in names_by_key.items():
            if len(names) == 1:
                name = names[0]
            else:
                name = resolved_conflicts[key]
            output.write(f"  [{lua_string(key)}] = {lua_string(name)},\n")
        output.write("}\n")


def generate_hashmap(
    input_path: Path,
    output_path: Path,
    read_names: Callable[[Path], tuple[dict[str, list[str]], int]],
    subject: str,
    name_label: str,
) -> None:
    if not input_path.is_file():
        print(f"No {subject} dump found at {input_path}; skipping it.")
        return

    names_by_key, row_count = read_names(input_path)
    previous_names = read_lua_hashmap(output_path)
    conflicts = {
        key: names
        for key, names in names_by_key.items()
        if len(names) > 1
    }

    resolved_conflicts: dict[str, str] = {}
    if conflicts:
        selections = resolve_conflicts(conflicts, previous_names, subject)
        if selections is None:
            print(f"Skipped {subject} hashmap: conflict resolution was cancelled.")
            return
        resolved_conflicts = selections

    write_lua(names_by_key, resolved_conflicts, output_path)
    print(
        f"Wrote {output_path}: {len(names_by_key)} {name_label} from {row_count} CSV "
        f"rows; resolved {len(conflicts)} conflicts."
    )


def main() -> None:
    script_directory = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Generate the itempanel and fluid Lua hashmaps."
    )
    parser.add_argument(
        "--itempanel-input",
        type=Path,
        default=script_directory / "Data Dumps" / "itempanel.csv",
        help="itempanel CSV (default: Data Dumps/itempanel.csv)",
    )
    parser.add_argument(
        "--itempanel-output",
        type=Path,
        default=script_directory / "hashmaps" / "itempanel.lua",
        help="itempanel Lua output (default: hashmaps/itempanel.lua)",
    )
    parser.add_argument(
        "--fluid-input",
        type=Path,
        default=script_directory / "Data Dumps" / "fluid.csv",
        help="fluid CSV (default: Data Dumps/fluid.csv)",
    )
    parser.add_argument(
        "--fluid-output",
        type=Path,
        default=script_directory / "hashmaps" / "fluid.lua",
        help="fluid Lua output (default: hashmaps/fluid.lua)",
    )
    arguments = parser.parse_args()

    generate_hashmap(
        arguments.itempanel_input,
        arguments.itempanel_output,
        read_items,
        "item",
        "keys",
    )
    generate_hashmap(
        arguments.fluid_input,
        arguments.fluid_output,
        read_fluids,
        "fluid",
        "names",
    )


if __name__ == "__main__":
    main()
