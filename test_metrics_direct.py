"""Direct test of workflow metrics to verify they work."""
import sys
sys.path.insert(0, ".")

from observability.metrics import record_workflow_started, record_workflow_complete
from prometheus_client import generate_latest, REGISTRY

print("Testing workflow metrics...")

# Record some metrics
record_workflow_started("screening")
record_workflow_complete("screening")
record_workflow_started("full")

# Check if they're in the registry
output = generate_latest(REGISTRY).decode('utf-8')

# Find workflow metrics
for line in output.split('\n'):
    if 'dd_workflows' in line and not line.startswith('#'):
        print(line)

print("\nIf you see metrics with values above, the metrics system works!")
print("If not, there's an issue with the metric recording.")
