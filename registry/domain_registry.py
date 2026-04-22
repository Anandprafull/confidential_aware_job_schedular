"""
Domain Registry: Maintains the inventory of nodes and their security state.

The registry is a "source of truth" for:
- Which nodes are available
- Their TEE capabilities
- Current attestation status
- Dirty/clean state
"""

from typing import List, Dict, Optional
from datetime import datetime

from core.node import Node, NodeState, TEEType
from core.attestation import AttestationToken


class DomainRegistry:
    """
    Registry that maintains the state of all compute nodes in the domain.
    
    The registry tracks:
    - Node inventory (ID → Node mapping)
    - Attestation state (latest token per node)
    - Dirty state (nodes requiring sanitization)
    - Node capabilities (TEE type, CPU cores)
    
    This is the "single source of truth" for the scheduler.
    """

    def __init__(self):
        """Initialize an empty registry."""
        self._nodes: Dict[str, Node] = {}
        self._attestation_index: Dict[str, AttestationToken] = {}

    def register_node(self, node: Node) -> None:
        """
        Register a new node in the domain.
        
        Args:
            node: Node to register
            
        Raises:
            ValueError: If node with same ID already exists
        """
        if node.node_id in self._nodes:
            raise ValueError(f"Node {node.node_id} already registered")
        self._nodes[node.node_id] = node

    def get_node(self, node_id: str) -> Optional[Node]:
        """
        Retrieve a node by ID.
        
        Args:
            node_id: ID of the node
            
        Returns:
            Node object if found, None otherwise
        """
        return self._nodes.get(node_id)

    def get_all_nodes(self) -> List[Node]:
        """
        Retrieve all registered nodes.
        
        Returns:
            List of all Node objects
        """
        return list(self._nodes.values())

    def get_nodes_by_state(self, state: NodeState) -> List[Node]:
        """
        Retrieve nodes in a specific state.
        
        Args:
            state: The NodeState to filter by
            
        Returns:
            List of nodes in the given state
        """
        return [node for node in self._nodes.values() if node.state == state]

    def get_nodes_by_tee_type(self, tee_type: TEEType) -> List[Node]:
        """
        Retrieve nodes with a specific TEE type.
        
        Args:
            tee_type: The TEE type to filter by (Intel_TDX, AMD_SEV, or None)
            
        Returns:
            List of nodes matching the TEE type
        """
        return [node for node in self._nodes.values() if node.tee_type == tee_type]

    def get_clean_nodes(self) -> List[Node]:
        """
        Retrieve all clean (non-dirty) nodes.
        
        Returns:
            List of nodes with is_dirty = False
        """
        return [node for node in self._nodes.values() if not node.is_dirty]

    def get_dirty_nodes(self) -> List[Node]:
        """
        Retrieve all dirty nodes (requiring sanitization).
        
        Returns:
            List of nodes with is_dirty = True
        """
        return [node for node in self._nodes.values() if node.is_dirty]

    def get_healthy_nodes(self) -> List[Node]:
        """
        Retrieve all healthy nodes (can accept jobs).
        
        Returns:
            List of nodes in HEALTHY state
        """
        return self.get_nodes_by_state(NodeState.HEALTHY)

    def update_attestation(self, node_id: str, token: AttestationToken) -> None:
        """
        Update a node's attestation token.
        
        Args:
            node_id: ID of the node
            token: New attestation token
            
        Raises:
            ValueError: If node not found
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found in registry")
        node.update_attestation(token)
        self._attestation_index[node_id] = token

    def mark_node_dirty(self, node_id: str, tenant_id: str) -> None:
        """
        Mark a node as dirty (used by a tenant; residual data present).
        
        Args:
            node_id: ID of the node
            tenant_id: Identifier of the tenant that used the node
            
        Raises:
            ValueError: If node not found
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found in registry")
        node.mark_dirty(tenant_id)

    def mark_node_clean(self, node_id: str) -> None:
        """
        Mark a node as clean (handover complete, safe for new tenants).
        
        Args:
            node_id: ID of the node
            
        Raises:
            ValueError: If node not found
        """
        node = self.get_node(node_id)
        if node is None:
            raise ValueError(f"Node {node_id} not found in registry")
        node.mark_clean()

    def get_registry_stats(self) -> Dict[str, int]:
        """
        Get statistics about the registry state.
        
        Returns:
            Dictionary with counts: total_nodes, healthy_nodes, dirty_nodes, etc.
        """
        all_nodes = self.get_all_nodes()
        return {
            "total_nodes": len(all_nodes),
            "healthy_nodes": len(self.get_healthy_nodes()),
            "dirty_nodes": len(self.get_dirty_nodes()),
            "in_handover_nodes": len(self.get_nodes_by_state(NodeState.IN_HANDOVER)),
            "unavailable_nodes": len(self.get_nodes_by_state(NodeState.UNAVAILABLE)),
            "tee_nodes": len([n for n in all_nodes if n.has_tee()]),
            "non_tee_nodes": len([n for n in all_nodes if not n.has_tee()]),
        }

    def __repr__(self) -> str:
        stats = self.get_registry_stats()
        return (f"DomainRegistry(total={stats['total_nodes']}, "
                f"healthy={stats['healthy_nodes']}, "
                f"dirty={stats['dirty_nodes']}, "
                f"tee={stats['tee_nodes']})")
