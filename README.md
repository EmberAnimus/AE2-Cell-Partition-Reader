# AE2 Cell Partition Reader

An OpenComputers Lua utility for inspecting storage cells in an Applied Energistics ME network. It scans attached transposers, identifies storage cells, and shows their contents in an interactive terminal interface. The hashmap files provide readable item and fluid names.

## Tested hardware

The project has been tested with:

- A Tier 3 screen.
- A Tier 3 computer.
- Two Tier 3 RAM sticks.

Other hardware confiurations may work, but have not been tested.

The reader also needs a transposer connected to the ME network and a Data Card that provides `component.data`. It uses the `nbt` Lua module; see the installation notes below if the computer reports that the module is missing.

## Installation

This method downloads the files directly to the computer from github. It requires working network access and the `wget` command. Use at least a Tier 3 disk drive as some of the files are large.

On the computer you plan to install the files into run the following code below. You can copy it then paste using the middle mouse button while having the computer screen open.

```text
cd /home
wget "https://raw.githubusercontent.com/EmberAnimus/AE2-Cell-Partition-Reader/refs/heads/main/read_cell" read_cell
wget "https://raw.githubusercontent.com/EmberAnimus/AE2-Cell-Partition-Reader/refs/heads/main/hashmaps/itempanel.lua" itempanel.lua
wget "https://raw.githubusercontent.com/EmberAnimus/AE2-Cell-Partition-Reader/refs/heads/main/hashmaps/fluid.lua" fluid.lua
```

If startup reports that it cannot find the `nbt` module, download the copy in this github into `/home` with wget:

```text
wget "https://raw.githubusercontent.com/EmberAnimus/AE2-Cell-Partition-Reader/refs/heads/main/nbt.lua" nbt.lua
```

Then start the reader:

```text
read_cell
```

## Controls

- **Up/Down** or **W/S**: scroll; **Page Up/Page Down**: move by a page.
- **/** or **F**: search; **Enter**: finish searching; **Esc**: clear the search.
- **E**: expand or collapse cells; **R** or **F5**: refresh; **Q**: quit.
- Click a cell line or use the mouse wheel to expand/collapse or scroll.

## Hashmap Regeneration

The hashmap-generation scripts run on a computer with Python. They read their CSV files from `Data Dumps` and write updated maps to `hashmaps`. If you wish to generate your own hashmaps, or need to update the data then you may download the fileset and run the python files below. 

If you are dumping your own data from NEI do make sure that all item sets are expanded, that seeing all items in creative is enabled in the gregtech config, and you dump both file sets needed.

```text
python hashmap_generator.py
```

This generates both item and fluid hashmaps. If either CSV dump is missing, the
generator reports it and continues with the other dump.


## License and disclaimer

This project is released under **The Unlicense**. See [`UNLICENSE`](./LICENSE) for the full text. The software is provided “as is,” without warranty; use it at your own risk.
