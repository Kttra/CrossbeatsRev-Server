# ARTEMiS Games Documentation

This toolkit supports crossbeats REV. only. Below are the supported version ids in order to use the corresponding  database importer command.

# Table of content

- [Supported Games](#supported-games)
    - [crossbeats REV.](#crossbeats-rev)


# Supported Games

Games listed below have been tested and confirmed working.

## crossbeats REV.

### SDCA

| Version ID | Version Name                       |
| ---------- | ---------------------------------- |
| 0          | crossbeats REV.                    |
| 1          | crossbeats REV. SUNRISE            |
| 2          | crossbeats REV. SUNRISE S2         |
| 3          | crossbeats REV. SUNRISE S2 Omnimix |

### Importer

In order to use the importer you need to use the provided `Export.csv` file:

```shell
python read.py --game SDCA --version <version ID> --binfolder titles/cxb/data
```

The importer for crossbeats REV. will import Music.

### Config

Config file is located in `config/cxb.yaml`.
