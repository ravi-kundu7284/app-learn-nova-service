import json

from app.models.user import User, UserRole


def _register_and_login(client, email: str, full_name: str = "Student Learner"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123", "full_name": full_name},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        data={"username": email, "password": "StrongPassword123"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, reg.json()["id"]


def test_ai_conversations_and_quota(client, monkeypatch):
    from app.api.v1 import ai

    async def fake_completion(messages, max_tokens=1400):
        return "Sliding window keeps a dynamic range [left, right] in O(n) time."

    monkeypatch.setattr(ai, "generate_completion", fake_completion)
    headers, _ = _register_and_login(client, "convo@example.com")

    convo = client.post(
        "/api/v1/ai/conversations",
        headers=headers,
        json={"title": "Sliding Window intuition", "context_type": "dsa"},
    )
    assert convo.status_code == 201
    convo_id = convo.json()["id"]

    msg_resp = client.post(
        f"/api/v1/ai/conversations/{convo_id}/messages",
        headers=headers,
        json={
            "content": "Why does sliding window beat O(n^2)?",
            "topic": "Sliding Window",
            "teaching_style": "simple_language",
        },
    )
    assert msg_resp.status_code == 200
    items = msg_resp.json()
    assert len(items) == 2
    assert items[1]["role"] == "assistant"
    assert "Sliding window" in items[1]["content"]

    detail = client.get(f"/api/v1/ai/conversations/{convo_id}", headers=headers)
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2

    quota = client.get("/api/v1/ai/quota", headers=headers)
    assert quota.status_code == 200
    assert quota.json()["tutor_turns_used"] == 1
    assert quota.json()["plan"] == "free"


def test_multi_branch_catalog_roadmap_and_lesson_progress(client):
    headers, _ = _register_and_login(client, "ece@example.com", "ECE Student")
    client.post(
        "/api/v1/onboarding",
        headers=headers,
        json={
            "profile": {
                "education_level": "undergraduate",
                "branch": "Electronics",
                "semester": 5,
                "experience_level": "beginner",
                "primary_goal": "Prepare for core and software placements",
                "career_goal": "Embedded & Backend Engineer",
                "interests": ["Embedded", "DSA"],
            },
            "preferences": {
                "preferred_language": "Hinglish",
                "explanation_style": "examples_first",
                "daily_study_minutes": 45,
                "budget_preference": "free",
                "content_formats": ["text", "practice", "project"],
            },
        },
    )

    tracks = client.get("/api/v1/tracks?access_tier=free", headers=headers)
    assert tracks.status_code == 200
    branches = {t["branch"] for t in tracks.json()}
    assert "Electronics" in branches
    assert "Computer Science" in branches
    assert "Mechanical" in branches

    roadmap = client.get("/api/v1/roadmaps/current", headers=headers)
    assert roadmap.status_code == 200
    assert roadmap.json()["branch"] == "Electronics"
    assert len(roadmap.json()["milestones"]) >= 3

    lesson = client.get("/api/v1/lessons/moving-average-sensor-filter", headers=headers)
    assert lesson.status_code == 200
    task_ids = [t["id"] for t in lesson.json()["tasks"]]
    assert len(task_ids) >= 2

    prog = client.post(
        "/api/v1/lessons/moving-average-sensor-filter/progress",
        headers=headers,
        json={"completed_tasks": task_ids, "mark_completed": True, "minutes_spent": 20},
    )
    assert prog.status_code == 200
    assert prog.json()["status"] == "completed"

    dash = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    assert dash.json()["lessons_completed"] == 1
    assert dash.json()["weekly_minutes"] >= 20


def test_trending_dsa_run_submit_and_hint(client):
    headers, _ = _register_and_login(client, "dsa@example.com")

    problems = client.get("/api/v1/dsa/problems?trending=true", headers=headers)
    assert problems.status_code == 200
    assert len(problems.json()) >= 5

    detail = client.get("/api/v1/dsa/problems/two-sum-pairs", headers=headers)
    assert detail.status_code == 200
    assert "reference_solution" not in detail.json()

    hint = client.post("/api/v1/dsa/problems/two-sum-pairs/hint", headers=headers, json={"hint_level": 1})
    assert hint.status_code == 200
    assert "O(n^2)" in hint.json()["hint"]

    good_code = (
        "def two_sum(nums, target):\n"
        "    seen = {}\n"
        "    for i, v in enumerate(nums):\n"
        "        if target - v in seen:\n"
        "            return [seen[target - v], i]\n"
        "        seen[v] = i\n"
        "    return []\n"
    )
    run_res = client.post(
        "/api/v1/dsa/problems/two-sum-pairs/run",
        headers=headers,
        json={"language": "python", "code": good_code},
    )
    assert run_res.status_code == 200
    assert run_res.json()["verdict"] == "accepted"

    sub_res = client.post(
        "/api/v1/dsa/problems/two-sum-pairs/submit",
        headers=headers,
        json={"language": "python", "code": good_code},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["verdict"] == "accepted"
    assert sub_res.json()["total_tests"] >= 4


def test_admin_ai_dsa_generation_validation_and_publish(client, monkeypatch):
    from app.api.v1 import admin as admin_router
    from app.db.session import get_db
    from app.main import app

    student_headers, _ = _register_and_login(client, "student@example.com")
    forbidden = client.get("/api/v1/admin/overview", headers=student_headers)
    assert forbidden.status_code == 403

    admin_headers, admin_id = _register_and_login(client, "admin@example.com", "Admin User")
    # Promote user to ADMIN in the test DB session
    db_gen = app.dependency_overrides[get_db]()
    db = next(db_gen)
    user = db.get(User, admin_id)
    user.role = UserRole.ADMIN
    db.commit()

    async def fake_dsa_ai(messages, max_tokens=2200):
        return json.dumps({
            "title": "Valid Balanced Brackets",
            "slug": "valid-balanced-brackets",
            "pattern": "Stack",
            "difficulty": "easy",
            "trend_tags": ["Trending 2026", "Stack"],
            "branch_tags": ["Computer Science", "Information Technology"],
            "statement_md": "Return True if brackets are balanced.",
            "constraints_md": "1 <= len(s) <= 10^4",
            "examples": [{"input": "s = '()[]'", "output": "True", "explanation": "Matches cleanly."}],
            "edge_cases": ["Empty string", "Unclosed opening bracket"],
            "hints": ["Use a stack.", "Match closing bracket to top of stack.", "Check stack is empty at end."],
            "function_name": "is_balanced",
            "starter_code": {"python": "def is_balanced(s: str) -> bool:\n    return False\n"},
            "reference_solution": (
                "def is_balanced(s):\n"
                "    pairs = {')': '(', ']': '[', '}': '{'}\n"
                "    st = []\n"
                "    for ch in s:\n"
                "        if ch in '([{':\n"
                "            st.append(ch)\n"
                "        elif not st or st.pop() != pairs.get(ch):\n"
                "            return False\n"
                "    return not st\n"
            ),
            "public_tests": [{"args": ["()[]"], "expected": True}],
            "hidden_tests": [{"args": ["([)]"], "expected": False}],
            "expected_time_complexity": "O(n)",
            "expected_space_complexity": "O(n)",
        })

    monkeypatch.setattr(admin_router, "generate_completion", fake_dsa_ai)
    gen = client.post(
        "/api/v1/admin/drafts/generate",
        headers=admin_headers,
        json={"content_type": "dsa_problem", "branch": "Computer Science", "topic": "Balanced Brackets", "difficulty": "easy", "pattern": "Stack"},
    )
    assert gen.status_code == 201
    draft = gen.json()
    assert draft["validation_status"] == "passed"

    approved = client.post(f"/api/v1/admin/drafts/{draft['id']}/approve", headers=admin_headers)
    assert approved.status_code == 200
    assert approved.json()["review_status"] == "approved"

    published = client.get("/api/v1/dsa/problems/valid-balanced-brackets", headers=student_headers)
    assert published.status_code == 200
    assert published.json()["source"] == "ai_verified"
