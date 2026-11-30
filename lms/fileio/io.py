from __future__ import annotations

import struct
from enum import StrEnum
from typing import BinaryIO, Generator, Type, Sequence

from io import BytesIO, IOBase, TextIOBase
from lms.fileio.encoding import FileEncoding
from lms.fileio.endian import FileEndian

PADDING_BYTE = b"\x00"


class LEStructs:
    INT8 = struct.Struct("<b")
    INT16 = struct.Struct("<h")
    INT32 = struct.Struct("<i")
    UINT8 = struct.Struct("<B")
    UINT16 = struct.Struct("<H")
    UINT32 = struct.Struct("<I")
    FLOAT32 = struct.Struct("<f")
    DOUBLE = struct.Struct("<d")

class BEStructs:
    INT8 = struct.Struct(">b")
    INT16 = struct.Struct(">h")
    INT32 = struct.Struct(">i")
    UINT8 = struct.Struct(">B")
    UINT16 = struct.Struct(">H")
    UINT32 = struct.Struct(">I")
    FLOAT32 = struct.Struct(">f")
    DOUBLE = struct.Struct(">d")


class FileReader:
    def __init__(
        self,
        data: BinaryIO | bytes | bytearray | memoryview,
        endian: FileEndian = FileEndian.LITTLE,
    ) -> None:
        self._stream: BinaryIO = None
        self._structs: Type[LEStructs | BEStructs] = None

        match data:
            case IOBase() if not isinstance(data, TextIOBase):
                self._stream = data
            case bytes() | bytearray() | memoryview():
                self._stream = BytesIO(data)
            case _:
                raise TypeError("The stream provided is not valid!")

        self.encoding = FileEncoding.UTF8
        self._structs = None
        self._endian = None
        self.set_endian(endian)

    @property
    def endian(self) -> FileEndian:
        return self._endian

    def set_endian(self, endian: FileEndian) -> None:
        self._endian = endian
        self._structs = LEStructs if endian is FileEndian.LITTLE else BEStructs

    def tell(self) -> int:
        return self._stream.tell()

    def skip(self, length: int) -> None:
        self._stream.read(length)

    def align(self, alignment: int) -> None:
        self.skip((-self.tell() % alignment + alignment) % alignment)

    def read_bytes(self, length: int) -> bytes:
        return self._stream.read(length)

    def seek(self, offset: int, whence: int = 0) -> None:
        (
            self._stream.seek(self.tell() + offset)
            if offset < 0
            else self._stream.seek(offset, whence)
        )

    def read_offset_array(self, count: int) -> Generator[int, None, None]:
        start = self.tell() - 4
        for _ in range(count):
            last = self.tell() + 4
            yield self.read_uint32() + start
            self.seek(last)

    def read_uint16_array(self, count: int) -> list[int]:
        return [self.read_uint16() for _ in range(count)]

    def read_int8(self) -> int:
        return self._structs.INT8.unpack(self._stream.read(1))[0]

    def read_int16(self) -> int:
        return self._structs.INT16.unpack(self._stream.read(2))[0]

    def read_int32(self) -> int:
        return self._structs.INT32.unpack(self._stream.read(4))[0]

    def read_uint8(self) -> int:
        return self._structs.UINT8.unpack(self._stream.read(1))[0]

    def read_uint16(self) -> int:
        return self._structs.UINT16.unpack(self._stream.read(2))[0]

    def read_uint32(self) -> int:
        return self._structs.UINT32.unpack(self._stream.read(4))[0]

    def read_float32(self) -> float:
        return self._structs.FLOAT32.unpack(self._stream.read(4))[0]

    def read_double(self) -> float:
        return self._structs.DOUBLE.unpack(self._stream.read(4))[0]

    def read_string_offset(self, section_start: int) -> str:
        offset = self.read_uint32()
        last_position = self.tell()
        self.seek(section_start + offset)
        string = self.read_encoded_string()
        self.seek(last_position)
        return string

    def read_string_len(self, length: int) -> str:
        return self._stream.read(length).decode("UTF-8")

    def read_encoded_string(self):
        result = bytearray()
        # Since these are @property attributes and process data these aren't instant calls
        # Save them before we loop for the fastest possible string process time
        width = self.encoding.width
        terminator = self.encoding.terminator

        while (raw_char := self.read_bytes(width)) != terminator:
            result.extend(raw_char)

        return result.decode(self.encoding.to_string_format(self.endian))

    def read_len_encoded_string(self, u8_prefix: bool = False):
        self.align(self.encoding.width)
        length = self.read_uint16() if not u8_prefix else self.read_uint8()
        return self.read_bytes(length).decode(
            self.encoding.to_string_format(self.endian)
        )


class FileWriter:
    def __init__(
        self,
        encoding: FileEncoding = FileEncoding.UTF8,
        endian: FileEndian = FileEndian.LITTLE,
    ) -> None:
        self.data = BytesIO(b"")
        self.encoding = encoding
        self._structs = None
        self._endian = None
        self.set_endian(endian)

    @property
    def endian(self) -> FileEndian:
        return self._endian

    def set_endian(self, endian: FileEndian) -> None:
        self._endian = endian
        self._structs = LEStructs if endian is FileEndian.LITTLE else BEStructs

    def skip(self, length: int) -> None:
        self.data.seek(length, 1)

    def get_stream_size(self) -> int:
        last_position = self.tell()
        self.seek(0, 2)
        size = self.tell()
        self.seek(last_position)
        return size

    def write_bytes(self, data: bytes) -> None:
        self.data.write(data)

    def seek(self, offset: int, whence: int = 0) -> None:
        self.data.seek(offset, whence)

    def tell(self) -> int:
        return self.data.tell()

    def write_alignment(self, data: bytes, alignment: int) -> int:
        data = data * self._align(self.tell(), alignment)
        self.write_bytes(data)
        return len(data)

    def write_uint16_array(self, array: Sequence[int]) -> None:
        for number in array:
            self.write_uint16(number)

    def write_int8(self, value: int) -> None:
        self.data.write(self._structs.INT8.pack(value))

    def write_int16(self, value: int) -> None:
        self.data.write(self._structs.INT16.pack(value))

    def write_int32(self, value: int) -> None:
        self.data.write(self._structs.INT32.pack(value))

    def write_uint8(self, value: int) -> None:
        self.data.write(self._structs.UINT8.pack(value))

    def write_uint16(self, value: int) -> None:
        self.data.write(self._structs.UINT16.pack(value))

    def write_uint32(self, value: int) -> None:
        self.data.write(self._structs.UINT32.pack(value))

    def write_float32(self, value: float) -> None:
        self.data.write(self._structs.FLOAT32.pack(value))

    def write_double(self, value: float) -> None:
        self.data.write(self._structs.DOUBLE.pack(value))

    def write_string(self, string: str) -> None:
        self.write_bytes(string.encode("UTF-8"))

    def write_len_encoded_string(self, string: str, u8_prefix: bool = False) -> None:
        if u8_prefix:
            self.write_uint8(len(string))
        else:
            self.write_uint16(len(string) * FileEncoding.UTF16.width)

        self.write_encoded_string(string, False)

    def write_encoded_string(self, string: str, terminate: bool = True) -> int:
        self.write_bytes(
            string := string.encode(self.encoding.to_string_format(self.endian))
        )
        length = len(string)

        if terminate:
            self.write_bytes(self.encoding.terminator)
            length += len(self.encoding.terminator)

        return length

    def _align(self, number: int, alignment: int) -> int:
        return (-number % alignment + alignment) % alignment

    def get_data(self) -> bytes:
        return self.data.getvalue()
