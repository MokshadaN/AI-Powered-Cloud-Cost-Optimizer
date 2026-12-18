import html

from app.validators.schemas import CostOptimizationReport


def render_report_html(report: CostOptimizationReport) -> str:
    analysis = report.analysis
    project_name = html.escape(report.project_name)
    status_label = "Over Budget" if analysis.is_over_budget else "Within Budget"
    status_class = "badge-over" if analysis.is_over_budget else "badge-ok"

    service_rows = []
    for service, cost in analysis.service_costs.items():
        escaped_service = html.escape(service)
        flag = (
            '<span class="badge badge-high">High</span>'
            if service in analysis.high_cost_services
            else '<span class="badge badge-normal">Normal</span>'
        )
        service_rows.append(
            f"<tr><td>{escaped_service}</td><td>INR {cost:,.2f}</td><td>{flag}</td></tr>"
        )

    recommendation_cards = []
    for idx, rec in enumerate(report.recommendations, start=1):
        steps_html = "".join(f"<li>{html.escape(step)}</li>" for step in rec.steps)
        providers_html = html.escape(", ".join(rec.cloud_providers))
        recommendation_cards.append(
            f"""
            <article class="card">
              <div class="card-header">
                <h3>{idx}. {html.escape(rec.title)}</h3>
                <span class="pill">{html.escape(rec.service)} &middot; {html.escape(rec.recommendation_type)}</span>
              </div>
              <p>{html.escape(rec.description)}</p>
              <div class="meta">
                <span><strong>Current Cost:</strong> INR {rec.current_cost:,.2f}</span>
                <span><strong>Est. Potential Savings:</strong> INR {rec.potential_savings:,.2f}</span>
                <span><strong>Effort:</strong> {html.escape(rec.implementation_effort)}</span>
                <span><strong>Risk:</strong> {html.escape(rec.risk_level)}</span>
                <span><strong>Providers:</strong> {providers_html}</span>
              </div>
              <ul>{steps_html}</ul>
            </article>
            """
        )

    total_savings = float(report.summary.get("total_potential_savings", 0.0))
    savings_pct = float(report.summary.get("savings_percentage", 0.0))
    disclaimer = html.escape(
        str(
            report.summary.get(
                "savings_disclaimer",
                "Potential savings are estimates, not guaranteed reductions.",
            )
        )
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{project_name} - Cloud Cost Optimization Report</title>
  <style>
    body {{ font-family: Segoe UI, Arial, sans-serif; margin: 0; padding: 24px; background: #f5f7fb; color: #1f2937; }}
    .container {{ max-width: 980px; margin: 0 auto; }}
    h1, h2, h3 {{ margin-top: 0; }}
    .summary-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin: 20px 0; }}
    .stat {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px; }}
    .stat-label {{ font-size: 13px; color: #6b7280; }}
    .stat-value {{ font-size: 22px; font-weight: 700; margin-top: 6px; }}
    .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
    .badge-over, .badge-high {{ background: #fee2e2; color: #991b1b; }}
    .badge-ok, .badge-normal {{ background: #dcfce7; color: #166534; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; overflow: hidden; margin-bottom: 24px; }}
    th, td {{ text-align: left; padding: 12px 14px; border-bottom: 1px solid #e5e7eb; }}
    th {{ background: #f9fafb; font-size: 13px; text-transform: uppercase; color: #4b5563; }}
    .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px; margin-bottom: 14px; }}
    .card-header {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; }}
    .pill {{ background: #e0e7ff; color: #3730a3; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 600; }}
    .meta {{ display: flex; flex-wrap: wrap; gap: 14px; font-size: 14px; color: #374151; margin: 10px 0; }}
    .note {{ font-size: 13px; color: #4b5563; margin-top: 20px; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Cloud Cost Optimization Report: {project_name}</h1>
    <span class="badge {status_class}">{status_label}</span>
    <div class="summary-grid">
      <div class="stat">
        <div class="stat-label">Total Monthly Cost</div>
        <div class="stat-value">INR {analysis.total_monthly_cost:,.2f}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Monthly Budget</div>
        <div class="stat-value">INR {analysis.budget:,.2f}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Budget Variance</div>
        <div class="stat-value">INR {analysis.budget_variance:+,.2f}</div>
      </div>
      <div class="stat">
        <div class="stat-label">Est. Potential Savings</div>
        <div class="stat-value">INR {total_savings:,.2f} ({savings_pct:.2f}%)</div>
      </div>
    </div>
    <h2>Cost by Service</h2>
    <table>
      <thead><tr><th>Service</th><th>Monthly Cost</th><th>Flag</th></tr></thead>
      <tbody>{"".join(service_rows)}</tbody>
    </table>
    <h2>Optimization Recommendations ({len(report.recommendations)})</h2>
    {"".join(recommendation_cards)}
    <p class="note"><strong>Note:</strong> {disclaimer}</p>
  </div>
</body>
</html>
"""
