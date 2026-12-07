import os
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping, Iterator, Self

from lms.common.field.lms_field import FieldValue, LMS_FieldMap
from lms.common.lms_constants import LMS_MINIMUM_VERSION, DEFAULT_SECTION_COUNT
from lms.common.lms_fileinfo import LMS_FileInfo
from lms.fileio.encoding import FileEncoding
from lms.fileio.endian import FileEndian
from lms.flowchart.definitions.node import (
    LMS_EntryNode,
    LMS_JumpNode,
    LMS_BranchNode,
    LMS_BaseNode,
    LMS_MessageNode,
    LMS_NodeParameter,
    verify_parameter_structure,
    LMS_EventNode,
)
from lms.flowchart.definitions.node_type import LMS_NodeParameterType
from lms.message.msbt import MSBT
from lms.source_extension import FileExtension
from lms.source_resolver import SourceResolver
from lms.titleconfig.config import TitleConfig
from lms.titleconfig.definitions.nodes import NodeConfig
from lms.titleconfig.definitions.project import Project


class MSBFSection(StrEnum):
    FLW3 = "FLW3"
    FEN1 = "FEN1"
    REF1 = "REF1"


class MSBF:
    """
    Class that represents a MSBF instance.
    """

    MAGIC = "MsgFlwBn"
    DEFAULT_SLOT_COUNT = 0x3B

    def __init__(
        self,
        info: LMS_FileInfo,
        source_resolver: SourceResolver | None,
        node_config: NodeConfig | None,
        msbt_override: MSBT | None = None,
        nodes: Mapping[int, LMS_BaseNode] | None = None,
        flowcharts: Mapping[str, LMS_EntryNode] | None = None,
    ):
        self._info = info if info is not None else LMS_FileInfo()
        self._source_resolver = source_resolver
        self._msbt_override = msbt_override
        self._node_config = node_config

        # While unlikely to vary, and have yet to find a file that changes the slot count (unlike MSBT)
        # it is wiser to store an editable attribute just in case a game decides to vary the amount.
        self.slot_count = MSBF.DEFAULT_SLOT_COUNT

        self._flowcharts = flowcharts or {}
        self._nodes = nodes or {}
        self._global_node_id = max(self._nodes, default=-1) + 1

    def __contains__(self, node: LMS_BaseNode) -> bool:
        return node.id in self._nodes

    def __getitem__(self, node_id: int) -> LMS_BaseNode:
        return self._nodes[node_id]

    def __len__(self) -> int:
        return len(self._nodes)

    def __iter__(self) -> Iterator[LMS_BaseNode]:
        return iter(self._nodes.values())

    @classmethod
    def new(
        cls,
        *,
        endian: FileEndian = FileEndian.LITTLE,
        encoding: FileEncoding = FileEncoding.UTF16,
        version: int = LMS_MINIMUM_VERSION,
        section_count: int = 2,
        config: TitleConfig | None = None,
        node_config: NodeConfig | None = None,
        project: Project | None = None,
        message_root: str | os.PathLike[str] | None = None,
        language: str | None = None,
        msbt_override: MSBT | None = None,
    ) -> Self:
        """
        Create a new MSBF instance.

        :param endian: the endian of the file.
        :param encoding: the file encoding.
        :param version: the file version.
        :param section_count: the number of sections.
        :param config: a TitleConfig override
        :param node_config: a NodeConfig override.
        :param project: a Project override.
        :param message_root: path to a message folder. Utilized for source resolving.
        :param language: an UMSBT language.
        :param msbt_override: the MSBT override.
        """
        if config is not None:
            node_config = node_config or config.global_node_config
            project = project or config.global_project

        source_resolver = None
        if message_root is not None:
            source_resolver = SourceResolver(config, project, message_root, node_config, language)

        return cls(LMS_FileInfo(endian, encoding, version, section_count), source_resolver, node_config, msbt_override)

    @property
    def info(self) -> LMS_FileInfo:
        """The file info for the MSBT instance."""
        return self._info

    @property
    def nodes(self) -> Mapping[int, LMS_BaseNode]:
        """Global node map for the file."""
        return MappingProxyType(self._nodes)

    @property
    def flowcharts(self) -> Mapping[str, LMS_EntryNode]:
        """The flowcharts of the MSBF instance."""
        return MappingProxyType(self._flowcharts)

    @property
    def flowchart_names(self) -> Mapping[LMS_EntryNode, str]:
        """Flowchart names for this instance, reverse map of the flowchart's property."""
        return MappingProxyType({entry:name for name, entry in self._flowcharts.items()})

    @property
    def source_resolver(self) -> SourceResolver | None:
        """The source resolver object tied to this MSBF instance."""
        return self._source_resolver

    def rename_flowchart(self, flowchart: str, new: str) -> None:
        """
        Rename a flowchart.

        :param flowchart: the flowchart to rename.
        :param new: the new flowchart name.
        """
        if flowchart not in self._flowcharts:
            raise KeyError(f"Flowchart '{flowchart}' was not found!")

        if new in self._flowcharts:
            raise KeyError(f"Flowchart '{new}' already exists!")

        self._flowcharts[new] = self._flowcharts.pop(flowchart)

    def get_flowchart_references(self, node: LMS_BaseNode) -> tuple[LMS_EntryNode, ...]:
        """
        Determines which flowcharts contain this node.

        :param node: The node to find references for.
        """
        return tuple(entry for entry in self._flowcharts.values() if node in entry)

    def add_message_node(self, label_index: int, msbt_index: int | None = None) -> LMS_MessageNode:
        """
        Adds a message node to the MSBF. Will inherit MSBT override if supplied.

        :param label_index: the index of the label in the MSBT.
        :param msbt_index: the MSBT file index.
        """
        if msbt_index is None:
            msbt_index = 0
            for node in self:
                if isinstance(node, LMS_MessageNode):
                    msbt_index = node.msbt_index
                    break

        return self._register_node(
            LMS_MessageNode(self._generate_next_id(), msbt_index, label_index,
                            source_resolver=self._source_resolver, msbt_override=self._msbt_override)
        )

    def add_message_node_msbt(self, msbt_filename: str) -> LMS_MessageNode:
        """
        Adds a message node to the MSBF based on the filename of the msbt in the project. Defaults to first entry
        of the msbt.

        :param msbt_filename: the filename of the msbt (with the ``.msbt`` extension).

        The msbt must exist in the project source files. To see valid files, view ``project.source_files``.
        """
        if self._source_resolver is None:
            raise ValueError("No message data was provided to add a node by filename.")

        return self._register_node(
            LMS_MessageNode(
                self._generate_next_id(),
                self._source_resolver.retrieve_source_index(msbt_filename),
                0,
                self._source_resolver,
            )
        )

    def add_branch_node(
        self,
        parameter_type: LMS_NodeParameterType,
        parameter_value: LMS_NodeParameter,
        condition_id: int,
    ) -> LMS_BranchNode:
        """
        Adds a branch node to the MSBF instance.

        :param parameter_type: parameter type of the node.
        :param parameter_value: parameter value.
        :param condition_id: the condition id of the node.

        """
        return self._register_node(
            LMS_BranchNode(
                self._generate_next_id(), parameter_type, parameter_value, condition_id
            )
        )

    def add_branch_node_definition(
        self, name: str, **parameters: FieldValue
    ) -> LMS_BranchNode:
        """
        Adds a branch node to the MSBF instance given its name,

        :param name: name of the node in the configuration.
        :param parameters: keyword arguments of parameters.
        """
        if self._node_config is None:
            raise ValueError(f"There is no node configuration!")

        definition = self._node_config.get_definition_by_name(name)

        return self._register_node(
            LMS_BranchNode(
                self._generate_next_id(),
                definition.parameter_type,
                LMS_FieldMap.from_dict(parameters, definition.parameter_definitions),
                definition.id,
                definition,
            )
        )

    def add_event_node(
        self,
        parameter_type: LMS_NodeParameterType,
        parameter_value: LMS_NodeParameter,
        event_id: int,
    ) -> LMS_EventNode:
        """
        Adds an event node to the MSBF instance.

        :param parameter_type: parameter type of the node.
        :param parameter_value: parameter value.
        :param event_id: the event id of the node.

        """
        return self._register_node(
            LMS_EventNode(
                self._generate_next_id(), parameter_type, parameter_value, event_id
            )
        )

    def add_event_node_definition(
        self, name: str, **parameters: FieldValue
    ) -> LMS_EventNode:
        """
        Adds an event node to the MSBF instance.

        :param name: name of the node in the configuration.
        :param parameters: keyword arguments of parameters.

        """
        if self._node_config is None:
            raise ValueError(f"There is no node configuration!")

        definition = self._node_config.get_definition_by_name(name)

        return self._register_node(
            LMS_EventNode(
                self._generate_next_id(),
                definition.parameter_type,
                LMS_FieldMap.from_dict(parameters, definition.parameter_definitions),
                definition.id,
                definition,
            )
        )

    def add_flowchart(
        self, name: str, entry: LMS_EntryNode = None
    ) -> LMS_EntryNode:
        """
        Add a flowchart to the MSBF instance.

        :param name: The name of the new flowchart.
        :param entry: The entry point of the new flowchart. If not provided, the method creates one.
        """
        if name in self.flowcharts:
            raise KeyError(f"Flowchart with name '{name}' already exists!")

        if entry is None:
            entry = LMS_EntryNode(self._generate_next_id())

        for node in entry.get_descendents():
            if node.id in self._nodes:
                continue
            self._nodes[node.id] = node

        self._flowcharts[name] = entry
        self._nodes = dict(sorted(self._nodes.items()))

        # Node IDs may not be sequential after user additions/deletions, so we track the absolute max value of
        # all nodes and store it so that _generate_next_id can set any IDs added via the flowchart correctly.
        self._global_node_id = max(self._nodes, default=-1) + 1

        return entry

    def add_jump_node(
        self, msbf_index: int | None = None, flowchart: str | None = None,
    ) -> LMS_JumpNode:
        """
        Adds a jump node to the msbf file.

        :param msbf_index: the index of the msbf. Some games use None for current flowchart, other the current msbf.
        :param flowchart: name of the flowchart to jump to. Only valid for local jumps.
        """
        node = LMS_JumpNode(self._generate_next_id(), msbf_index, self._source_resolver)
        if flowchart is not None:
            node.set_next_node(self._flowcharts[flowchart])
        return self._register_node(node)

    def add_jump_node_file(self, msbf_filename: str, flowchart: str | None = None) -> LMS_JumpNode:
        """
        Adds a jump node to the msbf based on the filename of the msbf in the project.

        :param flowchart: the name of the next flowchart to jump to.
        :param msbf_filename: name of the MSBF file in the source (with the ``.msbf`` extension).
        """
        if self._source_resolver is None:
            raise ValueError(f"A Source resolver or a message root must be provided when reading!")

        msbf_index = self._source_resolver.retrieve_source_index(msbf_filename)
        msbf: MSBF = self._source_resolver.resolve_source(msbf_index, FileExtension.MSBF)

        node = LMS_JumpNode(self._generate_next_id(), msbf_index, self._source_resolver)

        if flowchart is not None:
            if flowchart not in msbf.flowcharts:
                raise KeyError(f"Flowchart '{flowchart}' does not exist in '{msbf_filename}'!")
            node.set_next_node(msbf.flowcharts[flowchart])
        else:
            node.set_next_node(list(node.msbf.flowcharts.values())[0])

        return self._register_node(node)

    def replace_node(self, old_node: LMS_BaseNode, new_node: LMS_BaseNode) -> None:
        """
        Replaces an existing node with another node. Both must be of the same type.

        :param old_node: the original node.
        :param new_node: the replacement node (should be present in the MSBF).
        """
        if new_node not in self:
            raise KeyError(f"Node '{new_node.id}' does not exist in this flowchart!")

        if old_node not in self:
            raise KeyError(f"Node '{old_node.id}' does not exist in this flowchart!")

        if isinstance(old_node, LMS_EntryNode):
            raise ValueError("Entry nodes cannot be replaced!")

        if type(old_node) is not type(new_node):
            raise TypeError("Must replace nodes of the same type!")

        # Point all references to the new node
        for node in self:
            if isinstance(node, LMS_BranchNode):
                for case, branch in node.branches.items():
                    if branch is not old_node:
                        continue

                    node.set_branch_case(case, new_node)
            elif node.next_node is old_node:
                node.set_next_node(new_node)

        # Fix next node references
        # If the replacement node is a branch node we preserve all the outgoing branches
        if isinstance(old_node, LMS_BranchNode):
            if new_node.case_count < old_node.case_count:
                new_node.set_case_count(old_node.case_count)
            for case, branch in old_node.branches.items():
                new_node.set_branch_case(case, branch)
        else:
            new_node.set_next_node(old_node.next_node)

        del self._nodes[old_node.id]

    def destroy_node(self, to_delete: LMS_BaseNode) -> None:
        """
        Destroys a node and all its references.

        :param to_delete: The node to delete.
        """
        if to_delete.id not in self._nodes:
            raise KeyError(
                f"Node id '{to_delete.id}' does not exist in this flowchart!"
            )

        if isinstance(to_delete, LMS_EntryNode):
            raise ValueError("Entry nodes cannot be deleted!")

        # Check each node and all nested branches for the node, and destroy it
        new_next = to_delete.next_node
        for node in self:
            if isinstance(node, LMS_BranchNode):
                for case, branch in node.branches.items():
                    if branch is None:
                        continue
                    if branch is to_delete:
                        node.set_branch_case(case, branch.next_node)
                continue

            if node.next_node == to_delete:
                node.set_next_node(new_next)

        del self._nodes[to_delete.id]

    def delete_flowchart(self, name: str):
        """
        Delete a flowchart from the MSBF instance.

        All jump nodes that reference the flowchart will have their flowchart set to None.
        """

        if name not in self.flowcharts:
            raise KeyError(f"Flowchart with name {name} does not exist!")

        entry_node = self._flowcharts[name]

        for node in self:
            if isinstance(node, LMS_JumpNode) and node.next_node == entry_node:
                node.set_next_node(None)

        del self._nodes[entry_node.id]
        del self._flowcharts[name]

    def _register_node(self, node: LMS_BaseNode) -> LMS_BaseNode:
        if not isinstance(node, LMS_BaseNode):
            raise TypeError(
                f"Node type '{type(node).__name__}' is not a child of LMS_BaseNode!"
            )

        if node.id in self._nodes:
            raise ValueError(
                f"Node of ID '{node.id}' is already registered to this flowchart!"
            )

        self._nodes[node.id] = node
        return node

    def _generate_next_id(self) -> int:
        next_id = self._global_node_id
        self._global_node_id += 1
        return next_id
