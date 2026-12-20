from __future__ import annotations

import string
from dataclasses import dataclass
from types import MappingProxyType
from typing import Generator, TypeAlias, Mapping, TYPE_CHECKING, Iterator

from lms.source_extension import FileExtension

if TYPE_CHECKING:
    from lms.flowchart.msbf import MSBF

import lms.flowchart.definitions.lms_nodeexceptions as node_exceptions
from lms.common.field.lms_datatype import LMS_DataType, verify_number_from_datatype
from lms.common.field.lms_field import LMS_FieldMap, FieldValue
from lms.flowchart.definitions.node_type import LMS_NodeType, LMS_NodeParameterType

from lms.source_resolver import SourceResolver
from lms.message.lms_messagetext import LMS_MessageText
from lms.message.msbt import MSBT
from lms.message.msbtentry import MSBTEntry
from lms.titleconfig.definitions.nodes import NodeDefinition

LMS_NodeParameter: TypeAlias = LMS_FieldMap | int | str | tuple[int, ...]

NO_VALUE = 0xFFFF

@dataclass(frozen=True, slots=True)
class LMS_CaseOptions:
    cases: tuple[int, ...]
    label: str
    node: LMS_BaseNode | None

class LMS_BaseNode:
    """
    Class that represents common structure and methods for any LMS_Node.
    """

    __slots__ = ("_id", "_node_type", "_parameter_type", "_parameter_value", "_next_node")

    def __init__(
        self,
        node_id: int,
        node_type: LMS_NodeType,
        parameter_type: LMS_NodeParameterType,
        parameter_value: LMS_NodeParameter | None,
    ):
        self._id = node_id
        self._node_type = node_type

        self._parameter_type = parameter_type
        self._parameter_value = parameter_value

        self._next_node: LMS_BaseNode | None = None

    def __iter__(self) -> Iterator[LMS_BaseNode]:
        return iter(self.get_descendents())

    def __contains__(self, node: LMS_BaseNode) -> bool:
        if self is node:
            return True

        for descendent in self.get_descendents():
            if descendent is node:
                return True

        return False

    @property
    def id(self) -> int:
        """Node ID tied to this instance."""
        return self._id

    @property
    def type(self) -> LMS_NodeType:
        """The type of the node."""
        return self._node_type

    @property
    def next_node(self) -> LMS_BaseNode | None:
        """The next node instance."""
        return self._next_node

    @property
    def next_node_id(self) -> int | None:
        """The next node id of the node."""
        return self._next_node.id if self._next_node is not None else None

    @property
    def parameter_type(self) -> LMS_NodeParameterType:
        """The parameter type of the node."""
        return self._parameter_type

    @property
    def parameter_value(self) -> LMS_NodeParameter | None:
        """The parameter value of the node."""
        return self._parameter_value

    def set_next_node(self, node: LMS_BaseNode | None) -> LMS_BaseNode | None:
        """
        Set the next node for the instance.

        :param node: the node object, None for no next node.
        """
        self._next_node = node
        return node

    def get_descendents(self) -> Generator[LMS_BaseNode, None, None]:
        """Implementation of iterative DFS that yields descendents from a node."""
        visited = set()
        stack: list[LMS_BaseNode | None] = [self]

        while stack:
            current = stack.pop()

            if current is None:
                continue

            if current in visited:
                continue

            visited.add(current)
            yield current

            match current:
                # Prevent adding the entire next flowchart
                case LMS_JumpNode():
                    continue
                case LMS_BranchNode():
                    for node in current.branches.values():
                        if node is None:
                            continue

                        stack.append(node)
                case _:
                    if current.next_node is None:
                        continue

                    stack.append(current.next_node)


class LMS_MessageNode(LMS_BaseNode):
    """
    Class that represents a message node. Node utilized in junction with MSBT entries.
    """

    __slots__ = ("msbt_index", "label_index", "_source_resolver", "_msbt_override")

    def __init__(
        self,
        node_id: int,
        msbt_index: int | None,
        label_index: int,
        source_resolver: SourceResolver | None = None,
        msbt_override: MSBT | None = None,
    ):
        super().__init__(
            node_id,
            LMS_NodeType.MESSAGE,
            LMS_NodeParameterType.NONE,
            None,
        )

        self.msbt_index = msbt_index
        self.label_index = label_index
        self._source_resolver = source_resolver
        self._msbt_override = msbt_override

    @property
    def msbt_name(self) -> str | None:
        """Name of the MSBT resolved from the project."""
        if self._source_resolver is None:
            return None

        return self._source_resolver.retrieve_filename(self.msbt_index)

    @property
    def uses_msbt_override(self) -> bool:
        """Returns if the MSBT is from an override instead of a source."""
        return self._msbt_override is not None

    @property
    def msbt(self) -> MSBT | None:
        """MSBT instance the node references."""
        if self._msbt_override is not None:
            return self._msbt_override

        if self._source_resolver is None:
            return None

        self._source_resolver.validate()
        return self._source_resolver.resolve_source(self.msbt_index, self._source_resolver.msbt_extension)

    @property
    def msbt_entry(self) -> MSBTEntry:
        """The MSBTEntry instance tied to the node."""
        return self.msbt[self.label_index]

    @property
    def message(self) -> LMS_MessageText:
        """Message text tied to this node."""
        return self.msbt_entry.message

    def set_msbt_file(self, filename: str) -> None:
        """
        Sets the MSBT file based on the filename a project. This will set the entry to the first one in that file.

        :param filename: name of the msbt file.
        """
        if self._source_resolver is None:
            raise ValueError("No message data was provided!")

        self.msbt_index = self._source_resolver.retrieve_source_index(filename)
        self.label_index = 0

    def set_msbt_entry(self, entry: MSBTEntry) -> None:
        """
        Sets the entry of the MSBT file.

        :param entry: the entry of the file.
        """
        if entry not in self.msbt.entries:
            raise ValueError(f"This entry does not exist in the MSBT!")

        self.label_index = self.msbt.entries.index(entry)


class LMS_BranchNode(LMS_BaseNode):
    """
    Class that represents a branch node.
    """

    __slots__ = ("_condition_id", "_branches", "_definition")

    def __init__(
        self,
        node_id,
        parameter_type: LMS_NodeParameterType,
        parameter_value: LMS_NodeParameter,
        condition_id: int,
        definition: NodeDefinition | None = None,
    ):
        super().__init__(
            node_id,
            LMS_NodeType.BRANCH,
            parameter_type,
            parameter_value,
        )

        self._condition_id = condition_id
        self._branches: dict[int, LMS_BaseNode | None] = {}
        self._definition = definition

    def __repr__(self):
        if self._definition is None:
            return super().__repr__()
        return f"{self._definition.name}({ {field.name: field.value for field in self._parameter_value} } {self.id}"

    def set_next_node(self, node: LMS_BaseNode | None) -> LMS_BaseNode | None:
        raise NotImplementedError(
            "Use function set_branch_case to alter the flow of a branch node!"
        )

    def set_parameter(self, value: LMS_NodeParameter, parameter_type: LMS_NodeParameterType | None = None) -> None:
        """
        Alters the value of the parameter. There must not be a definition attached.

        :param value: the new value.
        :param parameter_type: optional parameter to change the type of the parameter.
        """
        if self._definition is not None:
            raise ValueError("Cannot mutate parameter when there is a definition!")

        if parameter_type is None:
            parameter_type = self._parameter_type

        verify_parameter_structure(value, parameter_type)

        if parameter_type in (LMS_NodeParameterType.PARAM_32_0, LMS_NodeParameterType.PARAM_32_1):
            verify_number_from_datatype(value, LMS_DataType.UINT32)
        elif parameter_type is not LMS_NodeParameterType.STRING:
            for i, parameter in enumerate(value):
                verify_number_from_datatype(parameter, parameter_type.sliced_datatype[i])

        self._parameter_type = parameter_type
        self._parameter_value = value

    def set_definition(self, definition: NodeDefinition, default_cases: bool = False, **parameters: FieldValue) -> None:
        """
        Alters the definition of the node.

        :param definition: the new NodeDefinition. None to clear the node of a definition.
        :param default_cases: to utilize the nodes default case values.
        :param parameters: optional keyword arguments of parameters matching the definition.
        """
        if definition.type is not LMS_NodeType.BRANCH:
            raise TypeError("The definition must be of type branch!")

        if parameters:
            fields = LMS_FieldMap.from_dict(parameters, definition.parameter_definitions)
        else:
            fields = LMS_FieldMap.create_default_map(definition.parameter_definitions)

        if default_cases and definition.enum_options:
            self.set_case_count(len(definition.enum_options))

        self._definition = definition
        self._condition_id = definition.id
        self._parameter_value = fields
        self._parameter_type = definition.parameter_type

    def clear_definition(self) -> None:
        """Clears the definition of the node and resets parameters to default encoded values."""
        if self.definition is None:
            return

        self._definition = None
        self._parameter_value = get_default_parameter(self.parameter_type)

    @property
    def definition(self) -> NodeDefinition | None:
        """The definition of the node if provided."""
        return self._definition

    @property
    def name(self) -> str | None:
        """Returns the name of the node. Must have provided a node configuration when reading the file."""
        if self._definition is None:
            return None

        return self._definition.name

    @property
    def condition_id(self):
        """Identifier that determines the branch condition."""
        return self._condition_id

    @condition_id.setter
    def condition_id(self, condition_id: int) -> None:
        if self._definition is not None:
            raise ValueError("Cannot mutate condition_id when there is a definition set!")

        self._condition_id = condition_id

    @property
    def case_count(self):
        """The amount of cases this branch node evaluates."""
        return len(self._branches)

    @property
    def branches(self) -> Mapping[int, LMS_BaseNode | None]:
        """The node branches."""
        return MappingProxyType(self._branches)

    def get_case_options(self, compress_shared_references: bool = False) -> tuple[LMS_CaseOptions, ...]:
        """
        Retrieves the cases from this node formatted with the proper messages.

        If a definition is provided, and either ``case_format`` or ``case_options`` are provided, the resulting
        message will utilize those values to format the message.

        :param compress_shared_references: whether to compress shared references into one case.
        """
        result = []
        case_map: dict[LMS_BaseNode | None, list[int]] = {}

        for case, branch in self._branches.items():
            case_map.setdefault(branch, []).append(case)

        if self.definition is not None:
            definition: NodeDefinition = self.definition

            # Handle enum options here
            # If compress_shared_references is on, merge the labels correctly
            if definition.enum_options:
                if compress_shared_references:
                    for branch, cases in case_map.items():
                        labels = []
                        for case in cases:
                            if (case_format := definition.enum_options.get(case)) is None:
                                labels.append(f"Case {case}")
                            else:
                                labels.append(self._format_case_message(case, case_format))

                        result.append(LMS_CaseOptions(tuple(cases), ", ".join(labels), branch))
                else:
                    for case, branch in self._branches.items():
                        if (case_format := definition.enum_options.get(case)) is None:
                            formatted_message = f"Case {case}"
                        else:
                            formatted_message = self._format_case_message(case, case_format)

                        result.append(LMS_CaseOptions((case,), formatted_message, branch))

                return tuple(result)

            # Custom format templates with parameters
            if definition.case_format is not None:
                if compress_shared_references:
                    for branch, cases in case_map.items():
                        case_message = self._format_case_message(
                            _merge_shared_cases(cases), definition.case_format
                        )
                        result.append(LMS_CaseOptions(tuple(cases), case_message, branch))
                else:
                    for case, branch in self._branches.items():
                        case_message = self._format_case_message(
                            case, definition.case_format
                        )
                        result.append(LMS_CaseOptions((case,), case_message, branch))

                return tuple(result)

        # Normal case messages
        if compress_shared_references:
            for branch, cases in case_map.items():
                case_message = (
                    f"Case {cases[0]}"
                    if len(cases) == 1
                    else f"Cases {_merge_shared_cases(cases)}"
                )
                result.append(LMS_CaseOptions(tuple(cases), case_message, branch))
        else:
            for case, branch in self._branches.items():
                case_message = f"Case {case}"
                result.append(LMS_CaseOptions((case, ), case_message, branch))

        return tuple(result)

    def _format_case_message(self, case_prefix: str, case_format: str):
        prefix = string.Template(case_format)

        # Unpack dict for formatting $case and $param formats
        # Allows inserting parameter values dynamically into the case message
        # This will run normally even without any valid formatting
        string_map = {}
        for param_definition in self.definition.parameter_definitions:
            string_map[param_definition.name] = self.parameter_value[
                param_definition.name
            ].value

        string_map["case"] = case_prefix
        return prefix.substitute(**string_map)

    def add_branch(self, node: LMS_BaseNode | None) -> None:
        """
        Adds a branch to the node.

        :param node: the node to add.
        """
        self._branches[self.case_count] = node

    def add_branches(self, *nodes: LMS_BaseNode | None) -> None:
        """
        Adds several branches to the node.

        :param nodes: arguments of nodes to add.
        """
        for node in nodes:
            self.add_branch(node)

    def set_case_count(self, count: int) -> None:
        """
        Adds or truncates the branch count.

        Truncating the cases will only result in End/Undefined/None cases being removed.

        :param count: the new branch count.
        """
        case_count = len(self._branches)

        if count < self.case_count:
            for case in range(count, case_count):
                if self._branches[case] is not None:
                    raise ValueError(
                        f"Cannot remove case {case} because it references a node!"
                    )

            for case in range(case_count - 1, count - 1, -1):
                self._branches.pop(case, None)
        else:
            for case in range(case_count, count):
                self._branches[case] = None

    def set_branch_case(self, case: int, new_node: LMS_BaseNode | None) -> None:
        """
        Alters an existing branch case.

        If setting a case to a new node object, ensured it is registered in the flowchart.

        :param case: the branch case to change.
        :param new_node: the new node to set.
        """
        if case not in self._branches:
            raise KeyError(f"The case '{case}' does not exist as a branch!")

        self._branches[case] = new_node


class LMS_EventNode(LMS_BaseNode):
    """
    Class that represents an event node. Node utilized for in-game actions.
    """

    __slots__ = ("_event_id", "_definition")

    def __init__(
        self,
        node_id: int,
        parameter_type: LMS_NodeParameterType,
        parameter_value: LMS_FieldMap | int | str | tuple[int, ...],
        event_id: int,
        definition: NodeDefinition | None = None,
    ):
        super().__init__(node_id, LMS_NodeType.EVENT, parameter_type, parameter_value)

        self._event_id = event_id
        self._definition = definition

    def __repr__(self):
        if self._definition is None:
            return super().__repr__()
        return f"{self._definition.name}({ {field.name: field.value for field in self._parameter_value} } {self.id}"

    @property
    def definition(self) -> NodeDefinition | None:
        """The definition of the node if provided."""
        return self._definition

    def set_parameter(self, value: LMS_NodeParameter, parameter_type: LMS_NodeParameterType | None = None) -> None:
        """
        Alters the value of the parameter. There must not be a definition attached.

        :param value: the new value.
        :param parameter_type: optional parameter to change the type of the parameter.
        """
        if self._definition is not None:
            raise ValueError("Cannot mutate parameter when there is a definition!")

        if parameter_type is None:
            parameter_type = self._parameter_type

        verify_parameter_structure(value, parameter_type)

        if parameter_type in (LMS_NodeParameterType.PARAM_32_0, LMS_NodeParameterType.PARAM_32_1):
            verify_number_from_datatype(value, LMS_DataType.UINT32)
        elif parameter_type is not LMS_NodeParameterType.STRING:
            for i, parameter in enumerate(value):
                verify_number_from_datatype(parameter, parameter_type.sliced_datatype[i])

        self._parameter_type = parameter_type
        self._parameter_value = value

    def set_definition(self, definition: NodeDefinition, **parameters: FieldValue) -> None:
        """
        Alters the definition of the node.

        :param definition: the new NodeDefinition.
        :param parameters: optional keyword arguments of parameters matching the definition.
        """
        if definition.type is not LMS_NodeType.EVENT:
            raise TypeError("The definition must be of type branch!")

        if parameters:
            fields = LMS_FieldMap.from_dict(parameters, definition.parameter_definitions)
        else:
            fields = LMS_FieldMap.create_default_map(definition.parameter_definitions)

        self._definition = definition
        self._event_id = definition.id
        self._parameter_value = fields
        self._parameter_type = definition.parameter_type

    def clear_definition(self) -> None:
        """Clears the definition of the node and resets parameters to default encoded values."""
        if self.definition is None:
            return

        self._definition = None
        self._parameter_value = get_default_parameter(self.parameter_type)

    @property
    def name(self) -> str | None:
        """Returns the name of the node. Must have provided a node configuration when reading the file."""
        if self._definition is None:
            return None

        return self._definition.name

    @property
    def event_id(self) -> int:
        """The identifier to determine which action to run."""
        return self._event_id

    @event_id.setter
    def event_id(self, event_id: int) -> None:
        if self._definition is not None:
            raise ValueError("Cannot mutate event_id when there is a definition set!")

        self._event_id = event_id

class LMS_EntryNode(LMS_BaseNode):
    """
    Class that represents an entry node. Node that is at the start of a flowchart.
    """

    __slots__ = ()

    def __init__(self, node_id: int):
        super().__init__(node_id, LMS_NodeType.ENTRY, LMS_NodeParameterType.NONE, None)

class LMS_JumpNode(LMS_BaseNode):
    """
    Class that represents a jump node. Node that jumps to another flowchart.
    """

    __slots__ = ("msbf_index", "_source_resolver", "_original_target_id")

    def __init__(
        self,
        node_id: int,
        msbf_index: int | None,
        source_resolver: SourceResolver | None,
        original_target_id: int | None = None,
    ):
        super().__init__(node_id, LMS_NodeType.JUMP, LMS_NodeParameterType.NONE, None)

        self.msbf_index = msbf_index
        self._source_resolver = source_resolver
        self._original_target_id = original_target_id

    @property
    def next_node_id(self) -> int | None:
        if self.next_node is not None:
            return super().next_node_id

        return self._original_target_id

    @next_node_id.setter
    def next_node_id(self, next_node_id: int | None) -> None:
        if next_node_id is not None:
            verify_number_from_datatype(next_node_id, LMS_DataType.UINT16)

        self._next_node = None
        self._original_target_id = next_node_id

    @property
    def msbf_name(self) -> str | None:
        """Name of the MSBF resolved from the project."""
        if self._source_resolver is None or self.msbf_index is None:
            return None

        return self._source_resolver.retrieve_filename(self.msbf_index)

    @property
    def msbf(self) -> MSBF | None:
        """MSBF instance the node reference."""
        if self._source_resolver is None or self.msbf_index is None:
            return None

        self._source_resolver.validate()
        return self._source_resolver.resolve_source(self.msbf_index, FileExtension.MSBF)

    def set_next_node(self, node: LMS_BaseNode | None) -> LMS_BaseNode | None:
        if node is None:
            self._original_target_id = None
        return super().set_next_node(node)

    def set_msbf_file(self, filename: str) -> None:
        """
        Sets the MSBF file based on the filename a project. This will set the flowchart to the first one in that file.

        :param filename: name of the msbf file.
        """
        if self._source_resolver is None:
            raise ValueError("No message data was provided!")

        self.msbf_index = self._source_resolver.retrieve_source_index(filename)

        if not self.msbf.flowcharts:
            raise KeyError(f"No flowcharts exist in {filename}!")

        self.set_next_node(list(self.msbf.flowcharts.values())[0])


def verify_parameter_structure(
    value: int | tuple[int, ...] | str, parameter_type: LMS_NodeParameterType
) -> None:
    if parameter_type is LMS_NodeParameterType.NONE:
        raise node_exceptions.LMS_NodeInvalidParameterTypeError(
            "There must be a parameter type!"
        )

    if not isinstance(value, parameter_type.builtin_type):
        raise node_exceptions.LMS_NodeInvalidParameterValueError(
            f"Parameter type {parameter_type} expects type {parameter_type.builtin_type},"
            f" but got {type(value)}."
        )

    if isinstance(value, tuple) and len(value) != parameter_type.value_count:
        raise node_exceptions.LMS_NodeMissingParameterValueError(
            f"Parameter type {parameter_type} expects {parameter_type.value_count} parameter values, got {len(value)}!"
        )

def get_default_parameter(parameter_type: LMS_NodeParameterType) -> str | int | tuple:
    match parameter_type:
        case LMS_NodeParameterType.PARAM_32_0 | LMS_NodeParameterType.PARAM_32_1:
            default = 0
        case LMS_NodeParameterType.STRING:
            default = ""
        case LMS_NodeParameterType.PARAM_16_16:
            default = (0, 0)
        case LMS_NodeParameterType.PARAM_16_8_8 | LMS_NodeParameterType.PARAM_8_8_16:
            default = (0, 0, 0)
        case _:
            default = (0, 0, 0, 0)
    return default

# https://stackoverflow.com/a/69711845
def _merge_shared_cases(cases: list[int]) -> str:
    result = []
    values = sorted(cases)

    first = last = values[0]

    for i in values[1:]:
        if i - last > 1:
            if first == last:
                result.append(str(first))
            else:
                result.append(f"{first}-{last}")
            first = i
        last = i

    if first == last:
        result.append(str(first))
    else:
        result.append(f"{first}-{last}")

    return ", ".join(result)

