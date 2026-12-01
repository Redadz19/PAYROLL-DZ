"""Payroll calculations using explicitly configured, date-effective rules.

No Algerian tax or social-contribution rate is hard-coded in this module.
"""
import json
from datetime import date


class MissingPayrollRule(ValueError):
    pass


def _active_rule(conn, code, on_date):
    row = conn.execute(
        """SELECT value, unit FROM tax_rules
           WHERE rule_code=? AND effective_from<=?
             AND (effective_to IS NULL OR effective_to>=?)
           ORDER BY effective_from DESC, id DESC LIMIT 1""",
        (code, on_date, on_date),
    ).fetchone()
    if row is None:
        raise MissingPayrollRule(f"قاعدة الحساب غير مضبوطة: {code}")
    return {"value": float(row["value"]), "unit": row["unit"]}


def _active_brackets(conn, code, on_date):
    rows = conn.execute(
        """SELECT lower_bound, upper_bound, rate FROM tax_brackets
           WHERE rule_code=? AND effective_from<=?
             AND (effective_to IS NULL OR effective_to>=?)
           ORDER BY lower_bound""",
        (code, on_date, on_date),
    ).fetchall()
    if not rows:
        raise MissingPayrollRule(f"جدول الشرائح غير مضبوط: {code}")
    brackets = [
        (float(r["lower_bound"]), None if r["upper_bound"] is None else float(r["upper_bound"]), float(r["rate"]))
        for r in rows
    ]
    # Reject ambiguous tax tables instead of silently under/over-calculating.
    if brackets[0][0] != 0:
        raise ValueError("يجب أن تبدأ شرائح IRG من الصفر.")
    for index, (lower, upper, rate) in enumerate(brackets):
        if rate < 0 or rate > 100:
            raise ValueError("نسبة شريحة IRG يجب أن تكون بين 0 و100.")
        if upper is None and index != len(brackets) - 1:
            raise ValueError("الشريحة المفتوحة يجب أن تكون الأخيرة.")
        if index < len(brackets) - 1:
            next_lower = brackets[index + 1][0]
            if upper is None or upper != next_lower:
                raise ValueError("شرائح IRG يجب أن تكون متصلة دون فجوات أو تداخل.")
    if brackets[-1][1] is not None:
        raise ValueError("يجب أن تكون الشريحة الأخيرة مفتوحة دون حد أعلى.")
    return brackets


def progressive_tax(amount, brackets):
    total = 0.0
    for lower, upper, rate in brackets:
        if amount <= lower:
            continue
        taxable_slice = amount - lower if upper is None else min(amount, upper) - lower
        if taxable_slice > 0:
            total += taxable_slice * rate / 100.0
    return round(total, 2)


def calculate_employee_pay(conn, employee_id, on_date):
    """Return a transparent calculation; on_date must be YYYY-MM-DD."""
    date.fromisoformat(on_date)
    employee = conn.execute("SELECT * FROM employees WHERE id=?", (employee_id,)).fetchone()
    if employee is None:
        raise ValueError("الموظف غير موجود.")

    base = float(employee["base_salary"])
    components = conn.execute(
        """SELECT sc.code, sc.name_ar, sc.component_type, sc.calculation_type,
                  ec.value, sc.included_in_cnas_base, sc.included_in_taxable_base
           FROM employee_components ec
           JOIN salary_components sc ON sc.id=ec.component_id
           WHERE ec.employee_id=? AND ec.start_date<=?
             AND (ec.end_date IS NULL OR ec.end_date>=?) AND sc.active=1
           ORDER BY sc.id""",
        (employee_id, on_date, on_date),
    ).fetchall()

    items = []
    earnings = 0.0
    deductions = 0.0
    cnas_base = base
    taxable_base = base
    for item in components:
        raw = float(item["value"])
        amount = base * raw / 100.0 if item["calculation_type"] == "percentage" else raw
        amount = round(amount, 2)
        is_earning = item["component_type"] == "earning"
        if is_earning:
            earnings += amount
            if item["included_in_cnas_base"]:
                cnas_base += amount
            if item["included_in_taxable_base"]:
                taxable_base += amount
        else:
            deductions += amount
        items.append({
            "code": item["code"], "name": item["name_ar"],
            "type": item["component_type"], "amount": amount,
            "cnas_included": bool(item["included_in_cnas_base"]),
            "taxable_included": bool(item["included_in_taxable_base"]),
        })

    # Monthly advance installments are treated as explicit payroll deductions.
    # The caller records these repayments only after the draft payroll calculation succeeds.
    advance_rows = conn.execute(
        """SELECT id, installment_amount, remaining_amount
           FROM advances
           WHERE employee_id=? AND issue_date<=? AND remaining_amount>0
             AND installment_amount>0
           ORDER BY issue_date, id""",
        (employee_id, on_date),
    ).fetchall()
    advance_repayments = []
    for advance in advance_rows:
        repayment = round(min(float(advance["installment_amount"]),
                              float(advance["remaining_amount"])), 2)
        if repayment > 0:
            deductions += repayment
            advance_repayments.append({"advance_id": int(advance["id"]), "amount": repayment})
            items.append({
                "code": f"ADVANCE-{advance['id']}",
                "name": "تسديد قسط سلفة",
                "type": "deduction",
                "amount": repayment,
                "cnas_included": False,
                "taxable_included": False,
            })

    gross = round(base + earnings, 2)
    deductions = round(deductions, 2)
    rules = {
        "CNAS_EMPLOYEE": _active_rule(conn, "CNAS_EMPLOYEE", on_date),
        "CNAS_EMPLOYER": _active_rule(conn, "CNAS_EMPLOYER", on_date),
    }
    cnas_employee = round(cnas_base * rules["CNAS_EMPLOYEE"]["value"] / 100.0, 2)
    cnas_employer = round(cnas_base * rules["CNAS_EMPLOYER"]["value"] / 100.0, 2)
    irg_brackets = _active_brackets(conn, "IRG", on_date)
    irg = progressive_tax(taxable_base, irg_brackets)
    net = round(gross - deductions - cnas_employee - irg, 2)

    return {
        "base_salary": round(base, 2), "bonuses": round(earnings, 2),
        "deductions": round(deductions, 2), "gross_salary": gross,
        "cnas_base": round(cnas_base, 2), "taxable_base": round(taxable_base, 2),
        "cnas_employee": cnas_employee, "cnas_employer": cnas_employer,
        "irg": irg, "net_salary": net, "items": items,
        "advance_repayments": advance_repayments,
        "rules_snapshot": json.dumps(rules | {"IRG_BRACKETS": irg_brackets}, ensure_ascii=False),
    }
