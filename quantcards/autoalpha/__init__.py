"""AutoAlpha: automated alpha-expression search."""

from .ast_nodes import (
    ConstantNode,
    FeatureNode,
    Node,
    OperatorNode,
    from_json,
    node_from_dict,
    to_json,
)
from .engine import (
    DEFAULT_FEATURE_FAMILIES,
    AutoAlpha,
    AutoAlphaConfig,
    Candidate,
    SearchReport,
    get_node_family,
)
from .executor import (
    ExecutionError,
    Executor,
    HealthReport,
    check_health,
    validate_no_lookahead,
)
from .pca_qd import (
    DEFAULT_PCA_THRESHOLD,
    DEFAULT_TRUE_THRESHOLD,
    DiversityRecord,
    first_principal_component,
    is_diverse_group,
    true_similarity,
)
from .search_space import (
    DEFAULT_EXCLUDED,
    ExpressionGenerator,
    SearchSpace,
    enumerate_depth1,
)

__all__ = [
    "Node",
    "FeatureNode",
    "ConstantNode",
    "OperatorNode",
    "node_from_dict",
    "to_json",
    "from_json",
    "Executor",
    "ExecutionError",
    "HealthReport",
    "check_health",
    "validate_no_lookahead",
    "SearchSpace",
    "ExpressionGenerator",
    "enumerate_depth1",
    "DEFAULT_EXCLUDED",
    "DiversityRecord",
    "first_principal_component",
    "true_similarity",
    "is_diverse_group",
    "DEFAULT_PCA_THRESHOLD",
    "DEFAULT_TRUE_THRESHOLD",
    "AutoAlpha",
    "AutoAlphaConfig",
    "Candidate",
    "SearchReport",
    "DEFAULT_FEATURE_FAMILIES",
    "get_node_family",
]
