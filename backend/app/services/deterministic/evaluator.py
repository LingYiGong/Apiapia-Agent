import re
from datetime import datetime
from typing import Optional, List
from app.services.deterministic.engine import (
    compute_char_count,
    compute_number_comparison,
    compute_arithmetic,
    compute_date_difference
)


def evaluate_deterministic_context(user_message: str) -> Optional[str]:
    if not user_message or not user_message.strip():
        return None

    msg = user_message.strip()
    findings: List[str] = []

    char_match_a = re.search(
        r'(?:单词|字符串|文本)?\s*["\'“‘]?([a-zA-Z0-9_\u4e00-\u9fa5]+)["\'”’]?\s*(?:中|里|里面)?\s*(?:有|包含|出现了)?\s*(?:几个|多少个|几处)\s*["\'“‘]?([a-zA-Z0-9_\u4e00-\u9fa5])["\'”’]?',
        msg,
        re.IGNORECASE
    )
    char_match_b = re.search(
        r'["\'“‘]?([a-zA-Z0-9_\u4e00-\u9fa5])["\'”’]?\s*在\s*["\'“‘]?([a-zA-Z0-9_\u4e00-\u9fa5]+)["\'”’]?\s*(?:中|里)?(?:有|出现)?(?:几个|多少次|几次)',
        msg,
        re.IGNORECASE
    )

    if char_match_a:
        word, char = char_match_a.group(1), char_match_a.group(2)
        res = compute_char_count(word, char)
        if res:
            findings.append(f"【精准字符统计事实】\n{res['explanation']}")
    elif char_match_b:
        char, word = char_match_b.group(1), char_match_b.group(2)
        res = compute_char_count(word, char)
        if res:
            findings.append(f"【精准字符统计事实】\n{res['explanation']}")

    num_comp_match = re.search(
        r'(-?\d+(?:\.\d+)?)\s*(?:和|与|跟|,|\s)\s*(-?\d+(?:\.\d+)?)\s*(?:谁|哪个|哪一个)?(?:大|小|更大|更小|的高|的低|比较|谁比较)',
        msg
    )
    if not num_comp_match:
        num_comp_match = re.search(
            r'(?:比较|比一比)\s*(-?\d+(?:\.\d+)?)\s*(?:和|与|跟)\s*(-?\d+(?:\.\d+)?)',
            msg
        )

    if num_comp_match:
        n1, n2 = num_comp_match.group(1), num_comp_match.group(2)
        comp_res = compute_number_comparison(n1, n2)
        if comp_res:
            findings.append(f"【高精度数值大小比对事实】\n{comp_res['explanation']}")

    arith_match = re.search(
        r'(\d+(?:\.\d+)?)\s*([\+\-\*\/×÷\^]|加|减|乘|除以|除|次方)\s*(\d+(?:\.\d+)?)\s*(?:等于|是多少|\=|\?)?',
        msg
    )
    if arith_match:
        a_n1, a_op, a_n2 = arith_match.group(1), arith_match.group(2), arith_match.group(3)
        arith_res = compute_arithmetic(a_n1, a_op, a_n2)
        if arith_res:
            findings.append(f"【高精度数学计算事实】\n{arith_res['explanation']}")

    current_year = datetime.now().astimezone().year
    date_match = re.search(
        r'距离\s*(\d{4})?年?\s*(\d{1,2})月(\d{1,2})[日号]?\s*(?:还有|相差|隔了)?\s*(?:几天|多少天)',
        msg
    )
    year_end_match = re.search(
        r'距离\s*(?:今年)?(?:年底|年末|元旦)\s*(?:还有|相差)?\s*(?:几天|多少天)',
        msg
    )

    if date_match:
        y_str, m_str, d_str = date_match.group(1), date_match.group(2), date_match.group(3)
        y = int(y_str) if y_str else current_year
        m = int(m_str)
        d = int(d_str)
        diff_res = compute_date_difference(y, m, d)
        if diff_res:
            findings.append(f"【本地日期与天数跨度推算事实】\n{diff_res['explanation']}")
    elif year_end_match:
        diff_res = compute_date_difference(current_year, 12, 31)
        if diff_res:
            findings.append(f"【本地日期与天数跨度推算事实】\n{diff_res['explanation']}")

    if not findings:
        return None

    return (
        "【系统本地确定性核验事实 (Deterministic Ground Truth)】\n"
        "以下是由系统后端本地沙箱精确计算得出的100%可靠物理/数学/统计事实依据。\n"
        "你在回答用户时，必须严格采纳并以此客观事实为绝对真理，严禁产生违背以下事实的逻辑幻觉：\n\n"
        + "\n\n".join(findings)
    )
