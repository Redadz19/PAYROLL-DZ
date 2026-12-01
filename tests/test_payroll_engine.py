import sqlite3
from app.database import SCHEMA
from app.payroll_engine import progressive_tax, calculate_employee_pay, MissingPayrollRule


def test_progressive_tax():
    assert progressive_tax(1500, [(0, 1000, 10), (1000, None, 20)]) == 200


def test_calculation_requires_explicit_rates():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E1','Ali','Test','2026-01-01',50000)""")
    try:
        calculate_employee_pay(conn, 1, "2026-12-01")
        assert False, "Missing legal rules must stop calculation"
    except MissingPayrollRule:
        pass


def test_calculation_with_configured_rules():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E1','Ali','Test','2026-01-01',50000)""")
    conn.executemany("INSERT INTO tax_rules(rule_code,label,value,unit,effective_from) VALUES(?,?,?,?,?)", [
        ("CNAS_EMPLOYEE","Test employee rate",9,"percent","2026-01-01"),
        ("CNAS_EMPLOYER","Test employer rate",26,"percent","2026-01-01"),
    ])
    conn.execute("INSERT INTO tax_brackets(rule_code,lower_bound,upper_bound,rate,effective_from) VALUES('IRG',0,NULL,10,'2026-01-01')")
    result = calculate_employee_pay(conn, 1, "2026-12-01")
    assert result["gross_salary"] == 50000
    assert result["cnas_employee"] == 4500
    assert result["cnas_employer"] == 13000
    assert result["irg"] == 5000
    assert result["net_salary"] == 40500


def test_calculation_rejects_gaps_in_irg_brackets():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E2','Sara','Test','2026-01-01',50000)""")
    conn.executemany("INSERT INTO tax_rules(rule_code,label,value,unit,effective_from) VALUES(?,?,?,?,?)", [
        ("CNAS_EMPLOYEE","Test employee rate",9,"percent","2026-01-01"),
        ("CNAS_EMPLOYER","Test employer rate",26,"percent","2026-01-01"),
    ])
    conn.executemany(
        "INSERT INTO tax_brackets(rule_code,lower_bound,upper_bound,rate,effective_from) VALUES('IRG',?,?,?,'2026-01-01')",
        [(0, 10000, 0), (12000, None, 20)]
    )
    try:
        calculate_employee_pay(conn, 1, "2026-12-31")
        assert False, "IRG gaps must be rejected"
    except ValueError as exc:
        assert "متصلة" in str(exc)



def test_advance_installment_is_included_and_capped_to_remaining_balance():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E3','Omar','Test','2026-01-01',50000)""")
    conn.executemany("INSERT INTO tax_rules(rule_code,label,value,unit,effective_from) VALUES(?,?,?,?,?)", [
        ("CNAS_EMPLOYEE","Test employee rate",0,"percent","2026-01-01"),
        ("CNAS_EMPLOYER","Test employer rate",0,"percent","2026-01-01"),
    ])
    conn.execute("INSERT INTO tax_brackets(rule_code,lower_bound,upper_bound,rate,effective_from) VALUES('IRG',0,NULL,0,'2026-01-01')")
    conn.execute("""INSERT INTO advances(employee_id,amount,issue_date,installment_amount,remaining_amount)
                    VALUES(1,10000,'2026-01-01',3000,1500)""")
    result = calculate_employee_pay(conn, 1, "2026-02-28")
    assert result["deductions"] == 1500
    assert result["net_salary"] == 48500
    assert result["advance_repayments"] == [{"advance_id": 1, "amount": 1500.0}]


def test_future_advance_is_not_deducted():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E4','Mina','Test','2026-01-01',50000)""")
    conn.executemany("INSERT INTO tax_rules(rule_code,label,value,unit,effective_from) VALUES(?,?,?,?,?)", [
        ("CNAS_EMPLOYEE","Test employee rate",0,"percent","2026-01-01"),
        ("CNAS_EMPLOYER","Test employer rate",0,"percent","2026-01-01"),
    ])
    conn.execute("INSERT INTO tax_brackets(rule_code,lower_bound,upper_bound,rate,effective_from) VALUES('IRG',0,NULL,0,'2026-01-01')")
    conn.execute("""INSERT INTO advances(employee_id,amount,issue_date,installment_amount,remaining_amount)
                    VALUES(1,10000,'2026-03-01',3000,10000)""")
    result = calculate_employee_pay(conn, 1, "2026-02-28")
    assert result["deductions"] == 0
    assert result["advance_repayments"] == []
