import pytest
import json
from httpx import AsyncClient

from app.models import Capsule, User, Role


@pytest.mark.asyncio
async def test_create_capsule_unauthorized(client: AsyncClient):
    response = await client.post("/api/capsules", json={
        "path": "src/auth/AGENT_MEMORY.md",
        "scope": ["src/auth/**"],
        "evidence": ["src/auth/session.ts", "tests/auth/test_session.py"],
        "invalidated_by": ["src/auth/oauth-state.ts"],
        "claims": [{"statement": "OAuth callback restores destination", "verifier": "tests/auth/test_callback.py"}],
        "content": "# Test Capsule\n\nThis is a test capsule.",
    })
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_capsule_path_validation():
    from app.api.capsules import validate_capsule_paths
    from fastapi import HTTPException

    # Valid paths
    validate_capsule_paths(["src/auth/**", "src/auth/session.ts#SessionService"])
    
    # Invalid paths
    with pytest.raises(ValueError):
        validate_capsule_paths(["/absolute/path"])
    
    with pytest.raises(ValueError):
        validate_capsule_paths(["../outside"])
    
    with pytest.raises(ValueError):
        validate_capsule_paths(["http://example.com"])


@pytest.mark.asyncio
async def test_capsule_content_hash():
    from app.api.capsules import compute_content_hash
    
    content = "# Test\n\nContent"
    hash1 = compute_content_hash(content)
    hash2 = compute_content_hash(content)
    assert hash1 == hash2
    assert len(hash1) == 64  # SHA256


@pytest.mark.asyncio
async def test_capsule_freshness_checker():
    from app.services.capsule_checker import check_capsule_freshness, CapsuleFreshness
    from app.models import Capsule
    
    # Create a capsule object (won't actually run git commands in test)
    capsule = Capsule(
        id=1,
        owner_id=1,
        path="src/test/AGENT_MEMORY.md",
        scope=json.dumps(["src/test/**"]),
        evidence=json.dumps(["src/test/file.py"]),
        invalidated_by=json.dumps([]),
        claims=json.dumps([]),
        content="# Test\n\nContent",
        content_hash="abc123",
        status="proposed",
    )
    
    # This will return UNKNOWN since not in git repo
    result = await check_capsule_freshness(capsule)
    assert result["state"] in [CapsuleFreshness.UNKNOWN, CapsuleFreshness.PROPOSED]
    assert "usable" in result
@pytest.mark.asyncio
async def test_capsule_claims_structure_validation():
    """Test that claims must have a 'statement' field."""
    from fastapi import HTTPException
    from app.api.capsules import CapsuleCreate

    # Valid claim with statement
    valid_create = CapsuleCreate(
        path="src/test/AGENT_MEMORY.md",
        scope=["src/test/**"],
        evidence=["src/test/file.py"],
        invalidated_by=[],
        claims=[{"statement": "OAuth callback restores destination", "verifier": "tests/auth/test_callback.py"}],
        content="# Test\n\nContent",
    )
    assert valid_create is not None

    # Invalid claim without statement
    try:
        invalid_create = CapsuleCreate(
            path="src/test/AGENT_MEMORY.md",
            scope=["src/test/**"],
            evidence=["src/test/file.py"],
            invalidated_by=[],
            claims=[{"verifier": "tests/auth/test_callback.py"}],  # missing "statement"
            content="# Test\n\nContent",
        )
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "statement" in str(e).lower()

    # Invalid claim with non-dict element
    try:
        invalid_create = CapsuleCreate(
            path="src/test/AGENT_MEMORY.md",
            scope=["src/test/**"],
            evidence=["src/test/file.py"],
            invalidated_by=[],
            claims=["not a dict"],  # not a dict
            content="# Test\n\nContent",
        )
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "dictionary" in str(e).lower()


@pytest.mark.asyncio
async def test_capsule_json_roundtrip():
    """Test that Capsule model fields round-trip correctly through JSON serialization."""
    from app.models import Capsule
    import json
    
    # Create a Capsule with all schema fields explicitly set
    capsule = Capsule(
        id=1,
        owner_id=1,
        path="src/auth/AGENT_MEMORY.md",
        scope=json.dumps(["src/auth/**", "src/auth/utils.py"]),
        evidence=json.dumps(["src/auth/session.ts", "src/auth/oauth-state.ts"]),
        invalidated_by=json.dumps(["src/auth/oauth-state.ts"]),
        claims=json.dumps([
            {"statement": "OAuth callback restores destination", "verifier": "tests/auth/test_callback.py"}
        ]),
        content="# Test Capsule\n\nThis is a test capsule.",
        content_hash="abc123",
        status="proposed",
    )
    
    # Verify fields are stored as JSON strings
    assert capsule.scope == json.dumps(["src/auth/**", "src/auth/utils.py"])
    assert capsule.evidence == json.dumps(["src/auth/session.ts", "src/auth/oauth-state.ts"])
    assert capsule.invalidated_by == json.dumps(["src/auth/oauth-state.ts"])
    assert capsule.claims == json.dumps([
        {"statement": "OAuth callback restores destination", "verifier": "tests/auth/test_callback.py"}
    ])
    
    # Verify roundtrip through json.loads
    assert json.loads(capsule.scope) == ["src/auth/**", "src/auth/utils.py"]
    assert json.loads(capsule.evidence) == ["src/auth/session.ts", "src/auth/oauth-state.ts"]
    assert json.loads(capsule.invalidated_by) == ["src/auth/oauth-state.ts"]
    assert json.loads(capsule.claims) == [
        {"statement": "OAuth callback restores destination", "verifier": "tests/auth/test_callback.py"}
    ]
