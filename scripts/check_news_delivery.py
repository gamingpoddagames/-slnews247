"""Check delivery reports after checkpointing. Never initiate external requests."""
import json
from pathlib import Path

FAILURES = {
    'delivery_error', 'integration_error', 'connection_required', 'connection_unavailable',
    'provider_limit_or_permission', 'failed_review_required', 'receipt_check_failed',
    'rate_limited', 'reserved_or_uncertain', 'direct_post_scope_or_app_review_required',
    'account_authorization_required', 'submission_requires_review', 'render_retry_next_run'
}


def problems(report, hd):
    if report.get('preview'):
        return []
    issues = []
    for route in ('youtube_shorts', 'tiktok_buffer', 'tiktok_delivery', 'tiktok_direct'):
        result = report.get(route) or {}
        status = result.get('status')
        if route == 'youtube_shorts' and status == 'setup_required':
            issues.append(route)
        elif result.get('errors') or status in FAILURES:
            issues.append(route)
    if all(report.get(route, {}).get('status') in (None, 'setup_required', 'disabled', 'awaiting_owner_connection')
           for route in ('tiktok_buffer', 'tiktok_direct', 'tiktok_delivery')):
        issues.append('tiktok_not_connected')
    if not hd or hd.get('status') in FAILURES or any(
            item.get('status') in FAILURES for item in hd.get('results', [])):
        issues.append('youtube_hd')
    return issues


def main():
    report = json.loads(Path('output/delivery_report.json').read_text())
    hd_file = Path('output/youtube_hd_delivery.json')
    hd = json.loads(hd_file.read_text()) if hd_file.exists() else {}
    if report.get('failed_feeds'):
        print('::warning::RSS sources without usable entries:', len(report['failed_feeds']))
    for key in ('youtube_shorts', 'tiktok_buffer', 'tiktok_delivery', 'tiktok_direct'):
        result = report.get(key, {})
        print(key, result.get('status'), 'new confirmations',
              result.get('sent', result.get('published', 0)))
    issues = problems(report, hd)
    if issues:
        raise SystemExit('Check delivery reports for ' + ', '.join(issues))


if __name__ == '__main__':
    main()
