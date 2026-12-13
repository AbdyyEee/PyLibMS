from typing import Callable

from lms.common.field.lms_datatype import (
    LMS_DataType,
)
from lms.common.field.lms_field import LMS_Field
from lms.fileio.io import FileReader, FileWriter
from lms.titleconfig.definitions.field import FieldDefinition


def read_field(
    reader: FileReader,
    definition: FieldDefinition,
    read_variable_width_value: Callable | None = None,
) -> LMS_Field:
    # String is excluded as their reading varies between MSBT/MSBF
    match definition.datatype:
        case LMS_DataType.UINT8:
            value = reader.read_uint8()
        case LMS_DataType.UINT16:
            value = reader.read_uint16()
        case LMS_DataType.UINT32:
            value = reader.read_uint32()
        case LMS_DataType.INT8:
            value = reader.read_int8()
        case LMS_DataType.INT16:
            value = reader.read_int16()
        case LMS_DataType.INT32:
            value = reader.read_int32()
        case LMS_DataType.FLOAT32:
            value = reader.read_float32()
        case LMS_DataType.DOUBLE:
            value = reader.read_double()
        case LMS_DataType.ENUM:
            if read_variable_width_value is not None:
                index = read_variable_width_value()
            else:
                index = reader.read_uint8()
            value = definition.enum_members[index]
        case LMS_DataType.BOOL:
            if read_variable_width_value is not None:
                value = bool(read_variable_width_value())
            else:
                value = bool(reader.read_uint8())
        case _:
            raise ValueError(f"Unsupported datatype: {definition.datatype}")

    return LMS_Field(value, definition)


def write_field(
    writer: FileWriter,
    field: LMS_Field,
    write_variable_width_value: Callable | None = None,
) -> None:
    match field.datatype:
        case LMS_DataType.UINT8:
            writer.write_uint8(field.value)
        case LMS_DataType.UINT16:
            writer.write_uint16(field.value)
        case LMS_DataType.UINT32:
            writer.write_uint32(field.value)
        case LMS_DataType.INT8:
            writer.write_int8(field.value)
        case LMS_DataType.INT16:
            writer.write_int16(field.value)
        case LMS_DataType.INT32:
            writer.write_int32(field.value)
        case LMS_DataType.FLOAT32:
            writer.write_float32(field.value)
        case LMS_DataType.DOUBLE:
            writer.write_double(field.value)
        case LMS_DataType.ENUM:
            value = {enum:i for i, enum in field.enum_members.items()}[field.value]
            if write_variable_width_value is not None:
                write_variable_width_value(value)
            else:
                writer.write_uint8(value)
        case LMS_DataType.BOOL:
            if write_variable_width_value is not None:
                write_variable_width_value(bool(field.value))
            else:
                writer.write_uint8(bool(field.value))
        case _:
            raise ValueError(f"Unsupported datatype: {field.datatype}")
