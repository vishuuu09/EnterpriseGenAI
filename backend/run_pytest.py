import subprocess
import sys

result = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/test_evaluation.py::TestCreateEvaluationAuthenticated::test_authenticated_user_can_create_evaluation", "-v", "--tb=long"],
    cwd="C:/Users/91918/EnterpriseGenAI/backend",
    capture_output=True,
    text=True,
    timeout=120
)

print("STDOUT:")
print(result.stdout[-3000:] if len(result.stdout) > 3000 else result.stdout)
print("\nSTDERR:")
print(result.stderr[-3000:] if len(result.stderr) > 3000 else result.stderr)
print(f"\nReturn code: {result.returncode}")
