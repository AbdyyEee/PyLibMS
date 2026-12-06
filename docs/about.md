# About
PyLibMS is a library built in Python 3.11 and above for reading and writing of revision >=3 of the libMessageStudio
(LMS) proprietary file formats from Nintendo. These include files generated for late **Wii** titles, **Nintendo 3DS**,
**Wii U**, **Mobile**, **Nintendo Switch/Switch 2** games

## Features
| Format  | Read | Write | Support                                                                                                                                                                                      |
|---------|------|-------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `MSBT`  | ✅   | ✅    | 1:1 reading and writing. Support for majority of sections. Full attribute (`ATR1`) decoding with configurations. Tag decoding 1:1 with the official Nintendo `.mstxt` file format.           |
| `UMSBT` | ✅   | ✅    | 1:1 reading and writing. Accessing, adding, inserting and deleting `MSBT` files within `UMSBT` archives.                                                                                     |
| `MSBF`  | ✅   | ✅    | 1:1 reading and writing flowcharts (`FLW3`). Support for custom node definitions, attaching names and descriptions to nodes. Altering parameter datatypes for flexibility between games.     |
| `MSBP`  | ✅   | ✅    | 1:1 reading and writing. Support for adding/editing colors, styles, and source files. Viewable metadata for tags and attributes. Utilized as optional metadata for configuration generation. |      

## Getting Started
PyLibMS is a python module. To install it, run the following command:

```aiignore
pip install pylibms
```

```{warning}
This library is only supported for Python version >= 3.11.
```

## Building from Source
Clone the repository, then run `pip install`.

```bash
git clone https://github.com/AbdyyEee/PylibMS.git
cd PyLibMS
pip install -e .
```