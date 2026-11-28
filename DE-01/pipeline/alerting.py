"""DE-01 local evidence plus optional SMTP or Slack delivery.

Defaults to dry_run: no external message is sent without local configuration.
"""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote
from urllib.request import Request, urlopen

CONFIG = Path('/opt/airflow/project/alert_settings.local.json')
EVENTS = Path('/opt/airflow/de01_alerts')


def settings():
    if not CONFIG.exists():
        return {'mode': 'dry_run'}
    value = json.loads(CONFIG.read_text(encoding='utf-8-sig'))
    if value.get('mode') not in {'dry_run', 'email', 'slack'}:
        raise ValueError('Alert mode must be dry_run, email or slack')
    return value


def field(value, name, default='unknown'):
    return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)


def make_event(kind, context):
    run = context.get('dag_run', {})
    task = context.get('task_instance') or context.get('ti') or {}
    dag_id = field(run, 'dag_id', field(task, 'dag_id'))
    run_id = field(run, 'run_id', field(run, 'dag_run_id', context.get('run_id', field(task, 'run_id'))))
    task_id = field(task, 'task_id', 'run_deadline')
    if dag_id == 'unknown' or run_id == 'unknown':
        raise ValueError('Notification context is missing DAG/run identity')
    deadline = context.get('deadline', {})
    url = f'http://localhost:8085/dags/{quote(str(dag_id), safe="")}/runs/{quote(str(run_id), safe="")}'
    return {'kind': kind, 'dag_id': str(dag_id), 'run_id': str(run_id),
            'task_id': str(task_id), 'deadline': str(field(deadline, 'deadline_time', 'not applicable')),
            'observed_at': datetime.now(timezone.utc).isoformat(), 'airflow_url': url,
            'runbook': 'docs/ALERTS_STEP7.md'}


def message(event):
    return '\n'.join(f'{key}: {value}' for key, value in event.items())


def deliver(config, event):
    mode = config['mode']
    text = message(event)
    if mode == 'dry_run':
        return 'recorded_only'
    if mode == 'email':
        email = config.get('email', {})
        required = ['host', 'port', 'username', 'password', 'from', 'to']
        if any(not email.get(key) for key in required):
            raise ValueError('Email configuration is incomplete')
        msg = EmailMessage()
        msg['Subject'] = f"[DE-01] {event['kind']}: {event['dag_id']}"
        msg['From'] = email['from']
        msg['To'] = email['to']
        msg.set_content(text)
        # STARTTLS only; credentials are never sent over unencrypted SMTP.
        with smtplib.SMTP(email['host'], int(email['port']), timeout=20) as smtp:
            smtp.ehlo()
            smtp.starttls(context=ssl.create_default_context())
            smtp.ehlo()
            smtp.login(email['username'], email['password'])
            smtp.send_message(msg)
        return 'smtp_accepted'
    if mode == 'slack':
        webhook = config.get('slack', {}).get('webhook_url', '')
        if not webhook.startswith('https://hooks.slack.com/services/'):
            raise ValueError('Expected an HTTPS Slack incoming webhook URL')
        request = Request(webhook, data=json.dumps({'text': text}).encode(),
                          headers={'Content-Type': 'application/json'}, method='POST')
        with urlopen(request, timeout=20) as response:
            if response.status != 200 or response.read().strip() != b'ok':
                raise RuntimeError('Slack did not acknowledge the message')
        return 'slack_accepted'
    raise ValueError('Unsupported delivery mode')


def emit(kind, context):
    import fcntl
    config = settings()
    event = make_event(kind, context)
    identity = '|'.join([config['mode'], kind, event['dag_id'], event['run_id'], event['task_id']])
    token = hashlib.sha256(identity.encode()).hexdigest()
    EVENTS.mkdir(parents=True, exist_ok=True)
    marker = EVENTS / f'{token}.sent'
    with (EVENTS / 'delivery.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if marker.exists():
            return
        try:
            outcome = deliver(config, event)
        except Exception as exc:
            # Exception text can contain a webhook URL or server response: do not log it.
            outcome = 'delivery_failed'
            event['error_type'] = type(exc).__name__
            event.update(mode=config['mode'], delivery=outcome)
            with (EVENTS / 'events.jsonl').open('a', encoding='utf-8') as log:
                log.write(json.dumps(event) + '\n')
            logging.error('DE-01 alert delivery failed (%s); inspect local alert settings', type(exc).__name__)
            raise RuntimeError('Alert delivery failed; see sanitized evidence') from None
        event.update(mode=config['mode'], delivery=outcome)
        with (EVENTS / 'events.jsonl').open('a', encoding='utf-8') as log:
            log.write(json.dumps(event) + '\n')
        marker.write_text(outcome, encoding='utf-8')
        logging.info('DE-01 alert outcome: %s', outcome)


def task_failure(context):
    emit('task_failure_after_retries', context)


async def deadline_callback(**kwargs):
    # Airflow 3.1's triggerer requires an async deadline callback.
    await asyncio.to_thread(emit, 'run_deadline_exceeded', kwargs.get('context', {}))
