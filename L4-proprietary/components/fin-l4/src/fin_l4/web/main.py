"""
FIN-L4 Web UI — FastAPI 主应用
基于 L3 web-common 组件库构建
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from jinja2 import FileSystemLoader
from decimal import Decimal
from pathlib import Path

from fin_l4.web.api import router

# 路径
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# ── L3 web-common 组件库 ──
_PROJECT_ROOT = BASE_DIR.resolve().parents[5]  # openclaw-v5.0/
_WEB_COMMON_DIR = _PROJECT_ROOT / "L3-business" / "components" / "web-common"
_WEB_COMMON_MACROS = _WEB_COMMON_DIR / "macros"
_WEB_COMMON_STATIC = _WEB_COMMON_DIR / "static"

app = FastAPI(
    title="FIN-L4 家庭理财管理系统",
    version="0.1.0",
    description="本地优先的家庭理财管理",
)

# ── 静态资源 ──
app.mount("/static/app", StaticFiles(directory=str(STATIC_DIR)), name="static-app")
app.mount("/static/web-common", StaticFiles(directory=str(_WEB_COMMON_STATIC)), name="web-common-static")

# ── Jinja2 模板 ──
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.loader = FileSystemLoader([str(TEMPLATES_DIR), str(_WEB_COMMON_MACROS)])

# 全局模板变量
templates.env.globals.update({
    "brand_name": "FIN-L4",
    "brand_icon": "💰",
    "storage_key": "fin-l4-theme",
    "sidebar_items": [
        {
            "title": "概览",
            "items": [
                {"id": "dashboard", "label": "仪表盘", "url": "/", "icon": "📊"},
            ]
        },
        {
            "title": "资产管理",
            "items": [
                {"id": "accounts", "label": "账户", "url": "/accounts", "icon": "🏦"},
                {"id": "transactions", "label": "记账", "url": "/transactions", "icon": "📝"},
                {"id": "budget", "label": "预算", "url": "/budget", "icon": "📋"},
                {"id": "import", "label": "导入", "url": "/import", "icon": "📤"},
            ]
        },
        {
            "title": "财务规划",
            "items": [
                {"id": "loans", "label": "贷款", "url": "/loans", "icon": "🏠"},
                {"id": "insurance", "label": "保险", "url": "/insurance", "icon": "🛡️"},
                {"id": "portfolio", "label": "投资", "url": "/portfolio", "icon": "📈"},
            ]
        },
        {
            "title": "分析工具",
            "items": [
                {"id": "reports", "label": "报表", "url": "/reports", "icon": "📑"},
                {"id": "advise", "label": "建议", "url": "/advise", "icon": "💡"},
                {"id": "rates", "label": "利率", "url": "/rates", "icon": "📉"},
            ]
        },
        {
            "title": "系统",
            "items": [
                {"id": "rules", "label": "规则", "url": "/rules", "icon": "📋"},
                {"id": "settings", "label": "设置", "url": "/settings", "icon": "⚙️"},
            ]
        },
    ],
})


# ========== 异常处理 ==========
@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    path = request.url.path
    if path.startswith("/api/"):
        return JSONResponse(status_code=400, content={"error": str(exc)})
    return templates.TemplateResponse(
        request, "error.html",
        {"error": str(exc), "active_page": ""},
        status_code=400,
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    path = request.url.path
    if path.startswith("/api/"):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})
    return templates.TemplateResponse(
        request, "error.html",
        {"error": exc.detail, "active_page": ""},
        status_code=exc.status_code,
    )


@app.exception_handler(Exception)
async def generic_error_handler(request: Request, exc: Exception):
    path = request.url.path
    msg = str(exc) if __debug__ else "Internal Server Error"
    if path.startswith("/api/"):
        return JSONResponse(status_code=500, content={"error": msg})
    return templates.TemplateResponse(
        request, "error.html",
        {"error": msg, "active_page": ""},
        status_code=500,
    )


# ========== 页面路由 ==========

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """仪表盘首页"""
    from fin_l4.db import get_db
    from fin_l4.services.report_svc import ReportService
    from fin_l4.services.account_svc import AccountService

    conn = get_db()
    report_svc = ReportService(conn)
    account_svc = AccountService(conn)

    try:
        bs = report_svc.balance_sheet("default")
        net_worth = bs.get("net_worth", "0")
        total_assets = bs.get("total_assets", "0")
        total_liabilities = bs.get("total_liabilities", "0")

        if total_assets != "0":
            ratio = (Decimal(total_liabilities) / Decimal(total_assets) * 100).quantize(Decimal("0.1"))
            debt_ratio = f"{ratio}%"
        else:
            debt_ratio = "--"
    except Exception:
        net_worth = "--"
        total_assets = "--"
        total_liabilities = "--"
        debt_ratio = "--"

    try:
        asset_distribution = report_svc.asset_distribution("default")
    except Exception:
        asset_distribution = []

    try:
        monthly_cashflow = report_svc.cashflow_monthly("default", 6)
    except Exception:
        monthly_cashflow = []

    try:
        accounts_raw = account_svc.list_accounts("default")
        accounts = []
        for acc in accounts_raw:
            balance = account_svc.get_balance(acc["id"])
            if balance != 0:
                accounts.append({"name": acc["name"], "balance": str(balance)})
    except Exception:
        accounts = []

    try:
        txns = report_svc.conn.execute(
            "SELECT * FROM fin4_transactions WHERE family_id = ? ORDER BY date DESC LIMIT 10",
            ("default",)
        ).fetchall()
        transactions = [{"date": t["date"], "note": t["note"] or "", "amount": t["amount"]} for t in txns]
    except Exception:
        transactions = []

    return templates.TemplateResponse(request, "dashboard.html", {
        "request": request,
        "active_page": "dashboard",
        "net_worth": net_worth,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "debt_ratio": debt_ratio,
        "asset_distribution": asset_distribution,
        "monthly_cashflow": monthly_cashflow,
        "accounts": accounts,
        "transactions": transactions,
    })


@app.get("/budget", response_class=HTMLResponse)
async def budget_page(request: Request, month: str = None):
    """预算管理页"""
    from datetime import date
    from fin_l4.db import get_db
    from fin_l4.services.budget_svc import BudgetService

    if month is None:
        month = date.today().strftime("%Y-%m")

    conn = get_db()
    svc = BudgetService(conn)
    overview = svc.get_overview("default", month)

    return templates.TemplateResponse(request, "budget.html", {
        "request": request,
        "active_page": "budget",
        "month": month,
        "overview": overview,
    })


@app.get("/import", response_class=HTMLResponse)
async def import_page(request: Request):
    """CSV 导入页"""
    return templates.TemplateResponse(request, "import.html", {
        "request": request,
        "active_page": "import",
    })


app.include_router(router)


# ========== M3 贷款详情 ==========

@app.get("/loans", response_class=HTMLResponse)
async def loans_page(request: Request):
    """贷款列表页"""
    from fin_l4.db import get_db
    from fin_l4.services.loan_svc import LoanService
    conn = get_db()
    svc = LoanService(conn)
    loans = svc.list_loans("default")
    return templates.TemplateResponse(request, "loans.html", {
        "request": request, "active_page": "loans", "loans": loans,
    })


@app.get("/loans/{loan_id}", response_class=HTMLResponse)
async def loan_detail_page(request: Request, loan_id: str):
    """贷款详情页"""
    from datetime import date
    from fin_l4.db import get_db
    from fin_l4.services.loan_svc import LoanService
    conn = get_db()
    svc = LoanService(conn)
    loan = svc.repo.get(loan_id)
    schedule = svc.get_schedule(loan_id)
    summary = svc.get_summary(loan_id)
    return templates.TemplateResponse(request, "loan_detail.html", {
        "request": request, "active_page": "loans",
        "loan": loan, "schedule": schedule, "summary": summary,
        "today": str(date.today()), "prepay_result": None,
    })


@app.post("/loans/{loan_id}/prepay")
async def loan_prepay(request: Request, loan_id: str):
    """提前还款"""
    from datetime import date
    from fin_l4.db import get_db
    from fin_l4.services.loan_svc import LoanService
    form = await request.form()
    amount = form.get("amount", "0")
    conn = get_db()
    svc = LoanService(conn)
    result = svc.execute_prepay(loan_id, amount)
    loan = svc.repo.get(loan_id)
    schedule = svc.get_schedule(loan_id)
    summary = svc.get_summary(loan_id)
    return templates.TemplateResponse(request, "loan_detail.html", {
        "request": request, "active_page": "loans",
        "loan": loan, "schedule": schedule, "summary": summary,
        "today": str(date.today()), "prepay_result": result,
    })


@app.post("/loans/{loan_id}/close")
async def loan_close(request: Request, loan_id: str):
    """结清贷款"""
    from fin_l4.db import get_db
    from fin_l4.services.loan_svc import LoanService
    conn = get_db()
    svc = LoanService(conn)
    svc.close_loan(loan_id)
    return RedirectResponse("/loans", status_code=303)


# ========== M3 保险详情 ==========

@app.get("/insurance", response_class=HTMLResponse)
async def insurance_page(request: Request):
    """保险列表页"""
    from fin_l4.db import get_db
    from fin_l4.services.insurance_svc import InsuranceService
    conn = get_db()
    svc = InsuranceService(conn)
    policies = svc.list_policies("default")
    return templates.TemplateResponse(request, "insurance.html", {
        "request": request, "active_page": "insurance", "policies": policies,
    })


@app.get("/insurance/coverage-gap", response_class=HTMLResponse)
async def coverage_gap_page(request: Request):
    """保障缺口分析页"""
    from fin_l4.db import get_db
    from fin_l4.services.insurance_svc import InsuranceService
    conn = get_db()
    svc = InsuranceService(conn)
    gaps = svc.get_coverage_gap("default")
    total_current = sum(float(g["current"]) for g in gaps)
    total_recommended = sum(float(g["recommended"]) for g in gaps)
    total_gap = sum(float(g["gap"]) for g in gaps)
    return templates.TemplateResponse(request, "coverage_gap.html", {
        "request": request, "active_page": "insurance",
        "gaps": gaps,
        "total_current": f"{total_current:,.2f}",
        "total_recommended": f"{total_recommended:,.2f}",
        "total_gap": f"{total_gap:,.2f}",
    })


@app.get("/insurance/{policy_id}", response_class=HTMLResponse)
async def insurance_detail_page(request: Request, policy_id: str):
    """保单详情页"""
    from fin_l4.db import get_db
    from fin_l4.services.insurance_svc import InsuranceService
    conn = get_db()
    svc = InsuranceService(conn)
    policy = svc.get_policy_detail(policy_id)
    gaps = svc.get_coverage_gap("default")
    return templates.TemplateResponse(request, "insurance_detail.html", {
        "request": request, "active_page": "insurance",
        "policy": policy, "cash_value_table": policy.get("cash_value_table", []),
        "coverage_gap": None, "surrender_value": None,
    })


@app.post("/insurance/{policy_id}/surrender")
async def insurance_surrender(request: Request, policy_id: str):
    """退保"""
    from fin_l4.db import get_db
    from fin_l4.services.insurance_svc import InsuranceService
    conn = get_db()
    svc = InsuranceService(conn)
    result = svc.surrender_policy(policy_id)
    policy = svc.get_policy_detail(policy_id)
    return templates.TemplateResponse(request, "insurance_detail.html", {
        "request": request, "active_page": "insurance",
        "policy": policy, "cash_value_table": policy.get("cash_value_table", []),
        "coverage_gap": None, "surrender_value": result["cash_value"],
    })


# ========== M3 投资详情 ==========

@app.get("/portfolio", response_class=HTMLResponse)
async def portfolio_page(request: Request):
    """投资列表页"""
    from fin_l4.db import get_db
    from fin_l4.services.portfolio_svc import PortfolioService
    conn = get_db()
    svc = PortfolioService(conn)
    portfolios = svc.list_portfolios("default")
    return templates.TemplateResponse(request, "portfolio.html", {
        "request": request, "active_page": "portfolio", "portfolios": portfolios,
    })


@app.get("/portfolio/{portfolio_id}", response_class=HTMLResponse)
async def portfolio_detail_page(request: Request, portfolio_id: str):
    """组合详情页"""
    from fin_l4.db import get_db
    from fin_l4.services.portfolio_svc import PortfolioService
    conn = get_db()
    svc = PortfolioService(conn)
    performance = svc.get_performance(portfolio_id)
    allocation = svc.get_allocation(portfolio_id)
    rebalance = svc.get_rebalance(portfolio_id)
    holdings = svc.get_holdings(portfolio_id)

    for h in holdings:
        gain = (float(h.get("current_price", 0) or 0) - float(h.get("cost_basis_price", 0) or 0)) * float(h.get("shares", 0) or 0)
        h["gain"] = f"{gain:,.2f}"

    return templates.TemplateResponse(request, "portfolio_detail.html", {
        "request": request, "active_page": "portfolio",
        "portfolio": {"id": portfolio_id, "name": ""},
        "performance": performance,
        "allocation": allocation.get("allocation", []),
        "rebalance": rebalance.get("suggestions", []),
        "holdings": holdings,
    })


@app.get("/accounts", response_class=HTMLResponse)
async def accounts_page(request: Request):
    """账户管理页"""
    return templates.TemplateResponse(request, "accounts.html", {
        "request": request, "active_page": "accounts",
    })


@app.get("/transactions", response_class=HTMLResponse)
async def transactions_page(request: Request):
    """记账页"""
    return templates.TemplateResponse(request, "transactions.html", {
        "request": request, "active_page": "transactions",
    })


@app.get("/rates", response_class=HTMLResponse)
async def rates_page(request: Request):
    """利率管理页"""
    return templates.TemplateResponse(request, "rates.html", {
        "request": request, "active_page": "rates",
    })


@app.get("/rules", response_class=HTMLResponse)
async def rules_page(request: Request):
    """分类规则管理页"""
    return templates.TemplateResponse(request, "rules.html", {
        "request": request, "active_page": "rules",
    })


@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    """设置页"""
    return templates.TemplateResponse(request, "settings.html", {
        "request": request, "active_page": "settings",
    })


@app.get("/health")
async def health():
    """健康检查"""
    return {"status": "ok", "version": "0.1.0", "layer": "L4"}


@app.get("/reports", response_class=HTMLResponse)
async def report_page(request: Request):
    """报表页"""
    from fin_l4.db import get_db
    from fin_l4.services.report_svc import ReportService

    conn = get_db()
    report_svc = ReportService(conn)

    bs = report_svc.balance_sheet("default")
    income = report_svc.income_summary("default")
    cashflow = report_svc.cashflow_monthly("default")

    return templates.TemplateResponse(request, "reports.html", {
        "request": request, "active_page": "reports",
        "balance_sheet": bs,
        "income_summary": income,
        "cashflow": cashflow,
    })


@app.get("/advise", response_class=HTMLResponse)
async def advise_page(request: Request):
    """理财建议页"""
    from fin_l4.db import get_db
    from fin_l4.services.advise_svc import AdviseService

    conn = get_db()
    advise_svc = AdviseService(conn)
    health = advise_svc.health_check("default", "35000", "20000")

    return templates.TemplateResponse(request, "advise.html", {
        "request": request, "active_page": "advise",
        "health": health,
    })
