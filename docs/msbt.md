from lms.message.msbt import MSBTfrom lms.message.msbt import MSBTfrom lms.message.msbtentry import MSBTEntryfrom lms.message.msbtentry import MSBTEntryfrom lms.message.tag.lms_tag import LMS_ControlTagfrom lms.message.tag.lms_tag import LMS_ControlTagfrom lms.message.tag.lms_tag import LMS_EncodedTagfrom lms.message.lms_messagetext import LMS_MessageText

# MSBT
MSBT (**M**essage **S**tudio **B**inary **T**ext) is a file format that stores message. It is commonly used in almost
every first party Nintendo game. Below are API examples to read, write and retrieve data from the format.

## Reading 
To read a MSBT file, you may utilize `read_msbt_path` if the file exists on disk or `read_msbt` for any `bytes` or
binary stream. `read_msbt_directory` will read an entire directory of MSBT files.

```python
from lms.message.msbtio import read_msbt_path, read_msbt, read_msbt_directory

# From a file path
msbt: MSBT = read_msbt_path("path/to/file.msbt")

# From a stream
with open("path/to/file.msbt", "rb") as f:
    msbt: MSBT = read_msbt(f)

# All MSBT files in a directory, keyed by the name of the file to its object
files: Mapping[str, MSBT] = read_msbt_directory("path/to/directory")
```

All functions return a `MSBT` object.

## MSBTEntry
MSBT store data per entry utilizing `MSBTEntry` objects. Indexing the MSBT instance  with an integer or string label is 
supported, alongside `len()` and convenient iteration. The name of the entry is accessed via the `name` property.

```python
# Accessing an individual entry
entry: MSBTEntry = msbt[0]
entry: MSBTEntry = msbt["Entry00"]

# Entry count
count = len(msbt)

# Iteration of entries
for entry in msbt:
   ...

# Name of the entry
label: str = entry.name # "Entry00"
```

### Message
To access text of the entry, utilize the `message` property. This returns a `LMS_MessageText` object.

```python 
# The message object
message: LMS_MessageText = entry.message

# Raw text
raw_text: str = message.text

# Editing text
message.text = "New text"
```

### Tags
PyLibMS stores message components in text and tag forms. The tag components are `LMS_EncodedTag` objects 
(represented in text like `[0:3 FF-FF-FF-FF], [0:4]`) unless a project is defined for that
MSBT instance. 

`LMS_MessageText` objects provide many ways to access properties of these tags and manipulate them.

```python 
# Tuple of all tags in the message
tags: tuple[LMS_ControlTag, ...] = message.tags 

# Mapping of each tag and their position in their text form
tags: Mapping[LMS_ControlTag, tuple[int, int]] = message.tag_positions
```

For an `LMS_EncodedTag` object, you may access the following properties:

```python 
# First tag of the message
tag: LMS_EncodedTag = message.tags[0]

# Group ID of the tag
group_id: int = tag.group_id

# Tag index within its group
tag_index: int = tag.tag_index 

# Parameters for the tag (padded with 0xCD for odd amounts)
parameters: tuple[str, ...] = tag.parameters

# Whether the tag is closing (i.e. [/0:4]
is_closing: bool = tag.is_closing 

# Whether it is a fall-back tag (error occurred during reading decoded tag)
is_fallback: bool = tag.is_fallback
```