from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning import ContentDraft, DSAProblem, Lesson, Module, Track
from app.models.user import User

_TRACKS = [
    {
        "slug": "cs-backend-bytes",
        "title": "Backend Engineering Bytes",
        "branch": "Computer Science",
        "category": "Computer Science",
        "level": "beginner",
        "access_tier": "free",
        "estimated_hours": 8,
        "icon": "⌘",
        "color": "blue",
        "description": "Learn backend fundamentals by building a URL shortener, rate limiter, and clean REST APIs step by step.",
        "outcome": "Build & verify 3 production-style mini-services",
        "modules": [
            {
                "order_index": 1,
                "title": "Problem Solving & Recursion Foundations",
                "summary": "Break complex problems into base and recursive steps.",
                "lessons": [
                    {
                        "slug": "understanding-recursion",
                        "order_index": 1,
                        "lesson_type": "byte_build",
                        "title": "Understanding Recursion by Building a Folder Scanner",
                        "summary": "Master base cases, call stacks, and tree traversal by writing a recursive directory size calculator.",
                        "estimated_minutes": 15,
                        "content_md": (
                            "## Why learn recursion by building?\n"
                            "Instead of memorizing factorials, real engineers use recursion to traverse nested folders, JSON trees, and dependency graphs.\n\n"
                            "### Two essential rules\n"
                            "1. **Base case**: When should the function stop calling itself?\n"
                            "2. **Recursive step**: How does each call shrink the input toward the base case?\n\n"
                            "### Your Micro-Build Task\n"
                            "Implement a recursive `folder_size(node)` calculator where each node is either an integer file size or a dictionary of child nodes."
                        ),
                        "tasks_json": [
                            {"id": "t1", "title": "Identify the base case for leaf integer sizes", "hint": "Return the integer directly when isinstance(node, int)."},
                            {"id": "t2", "title": "Sum nested dictionary children recursively", "hint": "Loop over node.values() and accumulate folder_size(child)."},
                            {"id": "t3", "title": "Handle empty folders safely (return 0)", "hint": "sum(...) over an empty dict naturally returns 0."},
                        ],
                        "starter_code": (
                            "def folder_size(node: int | dict) -> int:\n"
                            "    # TODO: Base case when node is a file size (int)\n"
                            "    # TODO: Recursive case when node is a folder (dict)\n"
                            "    pass\n"
                        ),
                    },
                    {
                        "slug": "build-url-shortener-byte",
                        "order_index": 2,
                        "lesson_type": "byte_build",
                        "title": "Build a Base62 URL Shortener Engine",
                        "summary": "Design collision-free short codes, in-memory mapping, and hit counters like a real Crio Byte.",
                        "estimated_minutes": 25,
                        "content_md": (
                            "## Micro-Build: URL Shortener\n"
                            "Every high-scale link shortener converts an auto-incrementing integer ID into a compact Base62 string (`0-9a-zA-Z`).\n\n"
                            "### Checkpoints\n"
                            "Complete the three engineering tasks below and log your implementation notes."
                        ),
                        "tasks_json": [
                            {"id": "u1", "title": "Implement Base62 encoder for positive integers", "hint": "Use repeated divmod(num, 62) with a 62-char alphabet."},
                            {"id": "u2", "title": "Store long_url <-> short_code bidirectional lookup", "hint": "Keep two dicts so duplicate URLs reuse codes."},
                            {"id": "u3", "title": "Track per-link click analytics", "hint": "Increment a counter dict on every resolve() call."},
                        ],
                        "starter_code": (
                            "ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'\n\n"
                            "def encode_base62(num: int) -> str:\n"
                            "    # TODO: Convert num into base62 string\n"
                            "    return ''\n"
                        ),
                    },
                ],
            }
        ],
    },
    {
        "slug": "cs-dsa-interview-sprint",
        "title": "Trending DSA Pattern Sprint",
        "branch": "Information Technology",
        "category": "Computer Science",
        "level": "intermediate",
        "access_tier": "free",
        "estimated_hours": 12,
        "icon": "⚡",
        "color": "mint",
        "description": "Master the highest-frequency interview patterns (Sliding Window, Two Pointers, DP, Monotonic Stack) with AI hints.",
        "outcome": "Solve 30+ verified trending DSA challenges",
        "modules": [
            {
                "order_index": 1,
                "title": "Sliding Window & Two Pointers",
                "summary": "Turn O(n^2) subarray loops into O(n) linear scans.",
                "lessons": [
                    {
                        "slug": "sliding-window-blueprint",
                        "order_index": 1,
                        "lesson_type": "concept",
                        "title": "The Sliding Window Mental Model",
                        "summary": "Learn when to expand the right pointer and shrink the left pointer.",
                        "estimated_minutes": 20,
                        "content_md": (
                            "## When to spot a Sliding Window problem\n"
                            "Whenever a question asks for the **longest/shortest contiguous subarray or substring** satisfying a condition, think Sliding Window.\n\n"
                            "### Template\n"
                            "1. Expand `right` to include `nums[right]`.\n"
                            "2. While the window becomes invalid, shrink `left`.\n"
                            "3. Update best answer."
                        ),
                        "tasks_json": [
                            {"id": "sw1", "title": "Trace fixed vs variable window invariants", "hint": "Fixed windows keep right - left + 1 == k."},
                            {"id": "sw2", "title": "Solve 'Longest Substring Without Repeating Characters' in Practice", "hint": "Track last seen index in a hash map."},
                        ],
                        "starter_code": "",
                    }
                ],
            }
        ],
    },
    {
        "slug": "ece-embedded-iot-lab",
        "title": "Embedded Systems & IoT Telemetry Lab",
        "branch": "Electronics",
        "category": "Electronics",
        "level": "beginner",
        "access_tier": "free",
        "estimated_hours": 7,
        "icon": "⚛",
        "color": "orange",
        "description": "Designed for ECE/EEE students: build finite-state controllers, ADC sensor filters, and packet parsers.",
        "outcome": "Complete an IoT sensor smoothing & packet decoder Byte",
        "modules": [
            {
                "order_index": 1,
                "title": "Sensor Signal Filtering & State Machines",
                "summary": "Clean noisy ADC readings and model hardware states deterministically.",
                "lessons": [
                    {
                        "slug": "moving-average-sensor-filter",
                        "order_index": 1,
                        "lesson_type": "lab",
                        "title": "Build a Moving-Average ADC Noise Filter",
                        "summary": "Apply sliding-window math from DSA directly to microcontroller temperature sensor streams.",
                        "estimated_minutes": 20,
                        "content_md": (
                            "## Connecting DSA to Electronics\n"
                            "Raw ADC readings from thermistors or accelerometers fluctuate due to EMI. "
                            "A circular-buffer moving average smooths readings in `O(1)` per sample without allocating dynamic memory.\n\n"
                            "### Lab Steps\n"
                            "Build a fixed-size ring buffer filter and verify step-response latency."
                        ),
                        "tasks_json": [
                            {"id": "e1", "title": "Implement ring buffer of window size N=5", "hint": "Use index = (index + 1) % N and maintain running_sum."},
                            {"id": "e2", "title": "Test spike rejection with a simulated 1023 glitch sample", "hint": "Check how median vs mean responds to single-sample spikes."},
                        ],
                        "starter_code": (
                            "class MovingAverageFilter:\n"
                            "    def __init__(self, size: int = 5):\n"
                            "        self.size = size\n"
                            "        self.buf = []\n\n"
                            "    def push(self, sample: float) -> float:\n"
                            "        # TODO: Maintain fixed window and return smoothed value\n"
                            "        return sample\n"
                        ),
                    }
                ],
            }
        ],
    },
    {
        "slug": "mech-simulation-bytes",
        "title": "Engineering Simulation & Beam Lab",
        "branch": "Mechanical",
        "category": "Mechanical & Civil",
        "level": "beginner",
        "access_tier": "free",
        "estimated_hours": 6,
        "icon": "⚙",
        "color": "violet",
        "description": "Built for Mechanical & Civil students: compute beam bending moments, safety factors, and thermo cycles in code.",
        "outcome": "Build a verified structural load & safety-factor analyzer",
        "modules": [
            {
                "order_index": 1,
                "title": "Computational Mechanics",
                "summary": "Automate repetitive engineering calculations with verifiable scripts.",
                "lessons": [
                    {
                        "slug": "cantilever-beam-analyzer",
                        "order_index": 1,
                        "lesson_type": "lab",
                        "title": "Cantilever Beam Stress & Deflection Calculator",
                        "summary": "Compute maximum bending moment, shear force, and tip deflection for point-loaded beams.",
                        "estimated_minutes": 20,
                        "content_md": (
                            "## Hands-On Engineering Computation\n"
                            "For a cantilever beam of length $L$ with point load $P$ at the free end:\n"
                            "- Max bending moment: $M_{\\max} = P \\cdot L$\n"
                            "- Tip deflection: $\\delta_{\\max} = \\frac{P L^3}{3 E I}$\n\n"
                            "Write a clean validator that flags designs exceeding allowable yield stress."
                        ),
                        "tasks_json": [
                            {"id": "m1", "title": "Calculate max bending moment and tip deflection", "hint": "Keep units consistent: N, m, Pa, m^4."},
                            {"id": "m2", "title": "Verify factor of safety >= 2.0", "hint": "FoS = yield_stress / max_bending_stress."},
                        ],
                        "starter_code": (
                            "def analyze_cantilever(load_n: float, length_m: float, e_pa: float, i_m4: float) -> dict:\n"
                            "    # TODO: Return max_moment_nm and tip_deflection_m\n"
                            "    return {'max_moment_nm': 0.0, 'tip_deflection_m': 0.0}\n"
                        ),
                    }
                ],
            }
        ],
    },
    {
        "slug": "business-unit-economics",
        "title": "Product Analytics & Unit Economics",
        "branch": "Business",
        "category": "Business",
        "level": "beginner",
        "access_tier": "free",
        "estimated_hours": 5,
        "icon": "↗",
        "color": "pink",
        "description": "For Business, Commerce & aspiring PMs: master CAC, LTV, cohort retention, and break-even modeling.",
        "outcome": "Build a SaaS/EdTech cohort & break-even calculator",
        "modules": [
            {
                "order_index": 1,
                "title": "Metrics That Matter",
                "summary": "Turn raw user cohorts into clear pricing and growth decisions.",
                "lessons": [
                    {
                        "slug": "edtech-unit-economics-byte",
                        "order_index": 1,
                        "lesson_type": "byte_build",
                        "title": "Model Affordable EdTech Unit Economics",
                        "summary": "Calculate contribution margin, AI inference cost per learner, and break-even subscribers.",
                        "estimated_minutes": 18,
                        "content_md": (
                            "## Real-World Case Study\n"
                            "How do you keep a learning platform free for most students while covering AI & server costs?\n"
                            "Analyze LTV/CAC ratios and model a sustainable free + ₹149/month student tier."
                        ),
                        "tasks_json": [
                            {"id": "b1", "title": "Compute monthly gross margin after AI token costs", "hint": "margin = subscription_price - monthly_ai_cost."},
                            {"id": "b2", "title": "Find minimum paid conversion % to sustain 1000 free users", "hint": "paid_users * margin >= free_users * free_ai_cost."},
                        ],
                        "starter_code": "",
                    }
                ],
            }
        ],
    },
    {
        "slug": "system-design-micro-builds",
        "title": "System Design & Scalable APIs (Plus)",
        "branch": "Computer Science",
        "category": "Computer Science",
        "level": "advanced",
        "access_tier": "affordable",
        "estimated_hours": 10,
        "icon": "✦",
        "color": "yellow",
        "description": "Affordable deep-dive buildouts: token-bucket rate limiter, distributed cache simulator, and mock architecture review.",
        "outcome": "Portfolio-ready distributed systems capstone",
        "modules": [
            {
                "order_index": 1,
                "title": "Traffic Control & Caching",
                "summary": "Protect APIs against bursts and design low-latency read paths.",
                "lessons": [
                    {
                        "slug": "token-bucket-rate-limiter",
                        "order_index": 1,
                        "lesson_type": "byte_build",
                        "title": "Build a Token-Bucket Rate Limiter",
                        "summary": "Implement burst-tolerant API rate limiting from scratch.",
                        "estimated_minutes": 30,
                        "content_md": (
                            "## System Design Byte\n"
                            "AI endpoints are expensive. A token bucket lets bursts pass smoothly while capping sustained request rates per learner."
                        ),
                        "tasks_json": [
                            {"id": "sd1", "title": "Refill tokens proportionally to elapsed time", "hint": "tokens = min(capacity, tokens + elapsed * refill_rate)."},
                            {"id": "sd2", "title": "Reject requests when tokens < 1 with retry-after hint", "hint": "Return False and wait_seconds = (1 - tokens) / refill_rate."},
                        ],
                        "starter_code": "",
                    }
                ],
            }
        ],
    },
]


_DSA_PROBLEMS = [
    {
        "slug": "two-sum-pairs",
        "title": "Pair Sum Target Lookup",
        "pattern": "Hash Map",
        "difficulty": "easy",
        "trend_score": 98,
        "trend_tags": ["Trending 2026", "Campus Placement", "Most Asked"],
        "branch_tags": ["Computer Science", "Information Technology", "Electronics", "All"],
        "statement_md": (
            "Given an integer list `nums` and an integer `target`, return the sorted indices `[i, j]` (`i < j`) "
            "of the two numbers such that they add up to `target`. Assume exactly one valid pair exists."
        ),
        "constraints_md": "- `2 <= len(nums) <= 10^4`\n- `-10^9 <= nums[i] <= 10^9`\n- Target time complexity: `O(n)`",
        "examples_json": [
            {"input": "nums = [2, 7, 11, 15], target = 9", "output": "[0, 1]", "explanation": "nums[0] + nums[1] == 9."},
            {"input": "nums = [3, 2, 4], target = 6", "output": "[1, 2]", "explanation": "2 + 4 == 6."},
        ],
        "edge_cases_json": ["Negative numbers", "Duplicate values like [3, 3] with target 6", "Pair at the very end"],
        "hints_json": [
            "Brute force checks every pair in O(n^2). Can you remember numbers you already saw?",
            "Store value -> index in a dictionary as you iterate.",
            "For each index i and num, check if (target - num) is already in seen; if so return [seen[target - num], i].",
        ],
        "function_name": "two_sum",
        "starter_code_json": {
            "python": "def two_sum(nums: list[int], target: int) -> list[int]:\n    # Write your O(n) solution here\n    return []\n",
            "javascript": "function two_sum(nums, target) {\n  // Write your O(n) solution here\n  return [];\n}\n",
        },
        "reference_solution": (
            "def two_sum(nums, target):\n"
            "    seen = {}\n"
            "    for i, val in enumerate(nums):\n"
            "        need = target - val\n"
            "        if need in seen:\n"
            "            return [seen[need], i]\n"
            "        seen[val] = i\n"
            "    return []\n"
        ),
        "public_tests_json": [
            {"args": [[2, 7, 11, 15], 9], "expected": [0, 1]},
            {"args": [[3, 2, 4], 6], "expected": [1, 2]},
        ],
        "hidden_tests_json": [
            {"args": [[3, 3], 6], "expected": [0, 1]},
            {"args": [[-3, 4, 3, 90], 0], "expected": [0, 2]},
            {"args": [[1, 5, 8, 12, 20], 32], "expected": [3, 4]},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(n)",
        "source": "curated",
    },
    {
        "slug": "max-subarray-window-k",
        "title": "Maximum Sum Subarray of Size K",
        "pattern": "Sliding Window",
        "difficulty": "easy",
        "trend_score": 95,
        "trend_tags": ["Trending 2026", "Sliding Window", "Product Companies"],
        "branch_tags": ["Computer Science", "Information Technology", "Electronics", "Mathematics"],
        "statement_md": (
            "Given an integer list `nums` and an integer `k`, find the maximum sum of any contiguous subarray of length `k`."
        ),
        "constraints_md": "- `1 <= k <= len(nums) <= 10^5`\n- Target time complexity: `O(n)`",
        "examples_json": [
            {"input": "nums = [2, 1, 5, 1, 3, 2], k = 3", "output": "9", "explanation": "Subarray [5, 1, 3] has maximum sum 9."},
        ],
        "edge_cases_json": ["All negative numbers", "k equals len(nums)", "k = 1"],
        "hints_json": [
            "Recomputing the sum of k elements from scratch takes O(n*k). Look at what changes when the window slides by 1.",
            "Add the incoming element nums[i] and subtract the outgoing element nums[i - k].",
            "Initialize window_sum = sum(nums[:k]), then iterate i from k to len(nums)-1 updating best = max(best, window_sum).",
        ],
        "function_name": "max_window_sum",
        "starter_code_json": {
            "python": "def max_window_sum(nums: list[int], k: int) -> int:\n    # Write your O(n) sliding window solution\n    return 0\n",
            "javascript": "function max_window_sum(nums, k) {\n  return 0;\n}\n",
        },
        "reference_solution": (
            "def max_window_sum(nums, k):\n"
            "    window = sum(nums[:k])\n"
            "    best = window\n"
            "    for i in range(k, len(nums)):\n"
            "        window += nums[i] - nums[i - k]\n"
            "        if window > best:\n"
            "            best = window\n"
            "    return best\n"
        ),
        "public_tests_json": [
            {"args": [[2, 1, 5, 1, 3, 2], 3], "expected": 9},
            {"args": [[2, 3, 4, 1, 5], 2], "expected": 7},
        ],
        "hidden_tests_json": [
            {"args": [[-5, -2, -8, -1], 2], "expected": -7},
            {"args": [[4, 2, 1], 3], "expected": 7},
            {"args": [[10], 1], "expected": 10},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(1)",
        "source": "curated",
    },
    {
        "slug": "longest-unique-substring",
        "title": "Longest Substring Without Repeating Characters",
        "pattern": "Sliding Window",
        "difficulty": "medium",
        "trend_score": 97,
        "trend_tags": ["Trending 2026", "FAANG Pattern", "Top Interview"],
        "branch_tags": ["Computer Science", "Information Technology"],
        "statement_md": (
            "Given a string `s`, return the length of the longest contiguous substring without duplicate characters."
        ),
        "constraints_md": "- `0 <= len(s) <= 5 * 10^4`\n- Target time complexity: `O(n)`",
        "examples_json": [
            {"input": 's = "abcabcbb"', "output": "3", "explanation": '"abc" has length 3.'},
            {"input": 's = "bbbbb"', "output": "1", "explanation": '"b" has length 1.'},
        ],
        "edge_cases_json": ["Empty string ''", "All unique characters", "Duplicate immediately at index 1"],
        "hints_json": [
            "Use two pointers left and right to maintain a window of unique characters.",
            "Store each character's last seen index so left can jump past duplicates directly.",
            "Ensure left never moves backward: if ch in seen and seen[ch] >= left: left = seen[ch] + 1.",
        ],
        "function_name": "longest_unique_len",
        "starter_code_json": {
            "python": "def longest_unique_len(s: str) -> int:\n    # Write your O(n) solution\n    return 0\n",
            "javascript": "function longest_unique_len(s) {\n  return 0;\n}\n",
        },
        "reference_solution": (
            "def longest_unique_len(s):\n"
            "    last = {}\n"
            "    left = 0\n"
            "    best = 0\n"
            "    for right, ch in enumerate(s):\n"
            "        if ch in last and last[ch] >= left:\n"
            "            left = last[ch] + 1\n"
            "        last[ch] = right\n"
            "        best = max(best, right - left + 1)\n"
            "    return best\n"
        ),
        "public_tests_json": [
            {"args": ["abcabcbb"], "expected": 3},
            {"args": ["bbbbb"], "expected": 1},
        ],
        "hidden_tests_json": [
            {"args": [""], "expected": 0},
            {"args": ["pwwkew"], "expected": 3},
            {"args": ["abba"], "expected": 2},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(min(n, alphabet))",
        "source": "curated",
    },
    {
        "slug": "daily-temperatures-stack",
        "title": "Next Warmer Day (Monotonic Stack)",
        "pattern": "Monotonic Stack",
        "difficulty": "medium",
        "trend_score": 93,
        "trend_tags": ["Trending 2026", "Monotonic Stack", "Product Companies"],
        "branch_tags": ["Computer Science", "Information Technology", "Electronics"],
        "statement_md": (
            "Given a list of daily temperatures `temps`, return a list `ans` where `ans[i]` is the number of days "
            "you have to wait after day `i` to get a warmer temperature. If no warmer day exists, `ans[i] = 0`."
        ),
        "constraints_md": "- `1 <= len(temps) <= 10^5`\n- Target time complexity: `O(n)`",
        "examples_json": [
            {"input": "temps = [73, 74, 75, 71, 69, 72, 76, 73]", "output": "[1, 1, 4, 2, 1, 1, 0, 0]", "explanation": "Wait days until strictly warmer temperature."},
        ],
        "edge_cases_json": ["Strictly decreasing temperatures", "Single element", "Equal temperatures are not warmer"],
        "hints_json": [
            "Notice we are looking for the 'next greater element' to the right.",
            "Keep a stack of indices whose temperatures are in decreasing order.",
            "When temps[i] > temps[stack[-1]], pop idx and set ans[idx] = i - idx.",
        ],
        "function_name": "daily_warmer_wait",
        "starter_code_json": {
            "python": "def daily_warmer_wait(temps: list[int]) -> list[int]:\n    # Use a monotonic decreasing stack of indices\n    return [0] * len(temps)\n",
            "javascript": "function daily_warmer_wait(temps) {\n  return new Array(temps.length).fill(0);\n}\n",
        },
        "reference_solution": (
            "def daily_warmer_wait(temps):\n"
            "    ans = [0] * len(temps)\n"
            "    stack = []\n"
            "    for i, t in enumerate(temps):\n"
            "        while stack and temps[stack[-1]] < t:\n"
            "            prev = stack.pop()\n"
            "            ans[prev] = i - prev\n"
            "        stack.append(i)\n"
            "    return ans\n"
        ),
        "public_tests_json": [
            {"args": [[73, 74, 75, 71, 69, 72, 76, 73]], "expected": [1, 1, 4, 2, 1, 1, 0, 0]},
            {"args": [[30, 40, 50, 60]], "expected": [1, 1, 1, 0]},
        ],
        "hidden_tests_json": [
            {"args": [[90, 80, 70]], "expected": [0, 0, 0]},
            {"args": [[55, 55, 60]], "expected": [2, 1, 0]},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(n)",
        "source": "curated",
    },
    {
        "slug": "house-robber-dp",
        "title": "Non-Adjacent Maximum Sum (1D DP)",
        "pattern": "Dynamic Programming",
        "difficulty": "medium",
        "trend_score": 94,
        "trend_tags": ["Trending 2026", "DP Foundation", "Campus Placement"],
        "branch_tags": ["Computer Science", "Information Technology", "Mathematics", "Business"],
        "statement_md": (
            "Given a list of non-negative integers `nums`, return the maximum sum you can obtain without picking two adjacent elements."
        ),
        "constraints_md": "- `1 <= len(nums) <= 10^4`\n- Target: `O(n)` time and `O(1)` space",
        "examples_json": [
            {"input": "nums = [2, 7, 9, 3, 1]", "output": "12", "explanation": "Pick 2 + 9 + 1 = 12."},
        ],
        "edge_cases_json": ["Single element", "Two elements", "Zeros in list"],
        "hints_json": [
            "At each index i, you have two choices: skip i or pick i (plus best up to i-2).",
            "Recurrence: dp[i] = max(dp[i-1], dp[i-2] + nums[i]).",
            "Keep only two rolling variables prev2 and prev1 for O(1) space.",
        ],
        "function_name": "max_non_adjacent",
        "starter_code_json": {
            "python": "def max_non_adjacent(nums: list[int]) -> int:\n    # Write your O(n) DP solution\n    return 0\n",
            "javascript": "function max_non_adjacent(nums) {\n  return 0;\n}\n",
        },
        "reference_solution": (
            "def max_non_adjacent(nums):\n"
            "    prev2 = 0\n"
            "    prev1 = 0\n"
            "    for x in nums:\n"
            "        curr = max(prev1, prev2 + x)\n"
            "        prev2, prev1 = prev1, curr\n"
            "    return prev1\n"
        ),
        "public_tests_json": [
            {"args": [[2, 7, 9, 3, 1]], "expected": 12},
            {"args": [[1, 2, 3, 1]], "expected": 4},
        ],
        "hidden_tests_json": [
            {"args": [[5]], "expected": 5},
            {"args": [[2, 1, 1, 2]], "expected": 4},
            {"args": [[0, 0, 0]], "expected": 0},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(1)",
        "source": "curated",
    },
    {
        "slug": "container-most-water",
        "title": "Container With Most Water",
        "pattern": "Two Pointers",
        "difficulty": "medium",
        "trend_score": 91,
        "trend_tags": ["Trending 2026", "Two Pointers", "Mechanical & CS"],
        "branch_tags": ["Computer Science", "Mechanical", "Civil", "Information Technology"],
        "statement_md": (
            "Given non-negative integers `heights` where each represents a vertical wall at index `i`, "
            "find two walls that together with the x-axis hold the maximum amount of water."
        ),
        "constraints_md": "- `2 <= len(heights) <= 10^5`\n- Target time complexity: `O(n)`",
        "examples_json": [
            {"input": "heights = [1, 8, 6, 2, 5, 4, 8, 3, 7]", "output": "49", "explanation": "Walls at index 1 (8) and 8 (7): min(8,7)*(8-1) = 49."},
        ],
        "edge_cases_json": ["Two walls only", "All zeros", "Monotonic increasing heights"],
        "hints_json": [
            "Start with the widest possible container: left = 0, right = n - 1.",
            "Area is limited by the shorter wall: min(heights[left], heights[right]) * (right - left).",
            "Move the pointer at the shorter wall inward to potentially find a taller wall.",
        ],
        "function_name": "max_water_area",
        "starter_code_json": {
            "python": "def max_water_area(heights: list[int]) -> int:\n    # Write your O(n) two-pointer solution\n    return 0\n",
            "javascript": "function max_water_area(heights) {\n  return 0;\n}\n",
        },
        "reference_solution": (
            "def max_water_area(heights):\n"
            "    left, right = 0, len(heights) - 1\n"
            "    best = 0\n"
            "    while left < right:\n"
            "        area = min(heights[left], heights[right]) * (right - left)\n"
            "        if area > best:\n"
            "            best = area\n"
            "        if heights[left] < heights[right]:\n"
            "            left += 1\n"
            "        else:\n"
            "            right -= 1\n"
            "    return best\n"
        ),
        "public_tests_json": [
            {"args": [[1, 8, 6, 2, 5, 4, 8, 3, 7]], "expected": 49},
            {"args": [[1, 1]], "expected": 1},
        ],
        "hidden_tests_json": [
            {"args": [[0, 0, 0]], "expected": 0},
            {"args": [[4, 3, 2, 1, 4]], "expected": 16},
        ],
        "expected_time_complexity": "O(n)",
        "expected_space_complexity": "O(1)",
        "source": "curated",
    },
]


def ensure_seeded(db: Session) -> None:
    """Populate multi-branch Crio-style tracks, trending DSA problems, and sample review drafts once."""
    existing_track = db.scalar(select(Track.id).limit(1))
    if existing_track is None:
        for t_data in _TRACKS:
            track = Track(
                slug=t_data["slug"],
                title=t_data["title"],
                branch=t_data["branch"],
                category=t_data["category"],
                level=t_data["level"],
                access_tier=t_data["access_tier"],
                estimated_hours=t_data["estimated_hours"],
                icon=t_data["icon"],
                color=t_data["color"],
                description=t_data["description"],
                outcome=t_data["outcome"],
                is_published=True,
            )
            db.add(track)
            db.flush()
            for m_data in t_data["modules"]:
                mod = Module(
                    track_id=track.id,
                    order_index=m_data["order_index"],
                    title=m_data["title"],
                    summary=m_data["summary"],
                )
                db.add(mod)
                db.flush()
                for l_data in m_data["lessons"]:
                    db.add(
                        Lesson(
                            slug=l_data["slug"],
                            module_id=mod.id,
                            order_index=l_data["order_index"],
                            lesson_type=l_data["lesson_type"],
                            title=l_data["title"],
                            summary=l_data["summary"],
                            content_md=l_data["content_md"],
                            tasks_json=l_data["tasks_json"],
                            starter_code=l_data.get("starter_code", ""),
                            estimated_minutes=l_data["estimated_minutes"],
                        )
                    )

    existing_dsa = db.scalar(select(DSAProblem.id).limit(1))
    if existing_dsa is None:
        for p_data in _DSA_PROBLEMS:
            db.add(DSAProblem(**p_data, is_published=True))

    existing_draft = db.scalar(select(ContentDraft.id).limit(1))
    if existing_draft is None:
        any_user_id = db.scalar(select(User.id).limit(1))
        if any_user_id:
            db.add(
                ContentDraft(
                    created_by=any_user_id,
                    content_type="dsa_problem",
                    branch="Computer Science",
                    topic="Merge Intervals (Calendar Conflicts)",
                    difficulty="medium",
                    payload_json={
                        "title": "Merge Overlapping Study Slots",
                        "slug": "merge-study-slots",
                        "pattern": "Intervals",
                        "difficulty": "medium",
                        "trend_tags": ["Trending 2026", "AI Draft"],
                        "branch_tags": ["Computer Science", "Information Technology"],
                        "statement_md": "Given a list of [start, end] intervals, merge all overlapping intervals.",
                        "constraints_md": "1 <= len(intervals) <= 10^4",
                        "examples": [{"input": "[[1,3],[2,6],[8,10]]", "output": "[[1,6],[8,10]]"}],
                        "edge_cases": ["Single interval", "Nested intervals"],
                        "hints": ["Sort intervals by start time first."],
                        "function_name": "merge_intervals",
                        "starter_code": {"python": "def merge_intervals(intervals):\n    return []\n"},
                        "reference_solution": (
                            "def merge_intervals(intervals):\n"
                            "    intervals.sort()\n"
                            "    out = []\n"
                            "    for s, e in intervals:\n"
                            "        if not out or s > out[-1][1]:\n"
                            "            out.append([s, e])\n"
                            "        else:\n"
                            "            out[-1][1] = max(out[-1][1], e)\n"
                            "    return out\n"
                        ),
                        "public_tests": [{"args": [[[1, 3], [2, 6], [8, 10]]], "expected": [[1, 6], [8, 10]]}],
                        "hidden_tests": [{"args": [[[1, 4], [2, 3]]], "expected": [[1, 4]]}],
                        "expected_time_complexity": "O(n log n)",
                        "expected_space_complexity": "O(n)",
                    },
                    validation_status="passed",
                    validation_log="Automated check passed (2/2 tests).",
                    review_status="needs_review",
                )
            )

    db.commit()
