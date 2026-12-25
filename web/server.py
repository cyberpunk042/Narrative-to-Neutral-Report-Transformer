"""
NTNRT Web API — Flask backend for the web interface.

Provides REST endpoints for:
- /api/transform — Transform narrative text
- /api/transform-stream — Transform with real-time streaming logs (SSE)
- /api/history — Get/save transformation history
- /api/examples — Sample narratives for testing
"""

import json
import os
import re
import sys
import logging
import queue
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from flask import Flask, jsonify, request, send_from_directory, Response

from factualreport import MODES, Engine, Options, __version__
from factualreport.ai.rephrase import is_available as rephrasing_available
from ntnrt.core.logging import configure_logging

# The page is served from here, so no cross-origin access is needed. Leaving CORS
# off keeps other websites from reading saved narratives through the browser.
app = Flask(__name__, static_folder=None)

UI_ASSETS = {'styles.css', 'app.js'}

# History storage directory
HISTORY_DIR = Path(__file__).parent / "history"
HISTORY_DIR.mkdir(exist_ok=True)

engine = Engine()


def make_report(text, mode, clean_report, use_llm, ai_review_provider, details=None,
               request_id=None, selection=None, profile=None):
    """Make a report with the choices from the page. Prose is the page's name for the full report."""
    return engine.run(text, Options(
        mode=mode if mode in ('structured', 'raw') else 'report',
        clean_report=clean_report,
        details=details or 'inline',
        rephrase=bool(use_llm),
        ai_review=ai_review_provider or 'off',
        **({'selection': selection} if selection else {}),
        **({'profile': profile} if profile else {}),
    ), request_id=request_id)


# =============================================================================
# API Routes
# =============================================================================

@app.route('/')
def index():
    """Serve the main interface."""
    return send_from_directory(Path(__file__).parent, 'index.html')


@app.route('/<asset>')
def ui_asset(asset):
    """Serve the interface's own files, and nothing else from this directory."""
    if asset not in UI_ASSETS:
        return jsonify({'error': 'Not found'}), 404
    return send_from_directory(Path(__file__).parent, asset)


@app.route('/api/transform', methods=['POST'])
def transform():
    """Transform narrative text to neutral representation."""
    data = request.json
    text = data.get('text', '')
    use_llm = data.get('use_llm', False)
    mode = data.get('mode', 'prose')  # prose, structured, raw
    clean_report = bool(data.get('clean_report', False))
    details = data.get('details')      # None: everything stays, unless clean_report says otherwise
    no_prose = data.get('no_prose', False)  # Fast mode - skip prose rendering
    ai_review = bool(data.get('ai_review', False))
    ai_review_provider = data.get('ai_review_provider') or 'auto'
    selection = data.get('selection')  # None: the Engine's default (strict)
    profile = data.get('profile')      # None: the Engine's default (law enforcement)

    if not isinstance(text, str) or not text.strip():
        return jsonify({'error': 'No text provided'}), 400

    try:
        try:
            report = make_report(text, mode, clean_report, use_llm, ai_review and ai_review_provider, details,
                                 selection=selection, profile=profile)
        except ValueError as e:
            # An unknown choice is the caller's error, not a server fault
            return jsonify({'error': str(e)}), 400
        if report.status == 'refused':
            return jsonify({'error': report.diagnostics[0].message}), 400
        # A clean report's source does not have the original text
        result, structured, source = report.result, report.content, report.source
        
        # Organize identifiers by type for easy consumption
        identifiers_by_type = {}
        for ident in result.identifiers:
            type_key = ident.type.value if hasattr(ident.type, 'value') else str(ident.type)
            if type_key not in identifiers_by_type:
                identifiers_by_type[type_key] = []
            identifiers_by_type[type_key].append({
                'id': ident.id,
                'value': ident.value,
                'original_text': ident.original_text,
                'confidence': ident.confidence,
                'source_segment': ident.source_segment_id,
            })
        
        # Build atomic statements from result
        atomic_statements_output = []
        for stmt in result.atomic_statements:
            stmt_type = stmt.type_hint.value if hasattr(stmt.type_hint, 'value') else str(stmt.type_hint)
            atomic_statements_output.append({
                'id': stmt.id,
                'type': stmt_type,
                'text': stmt.text,
                'segment_id': stmt.segment_id,
                'confidence': stmt.confidence,
                'clause_type': stmt.clause_type,
                'connector': stmt.connector,
                'derived_from': stmt.derived_from,
                'flags': stmt.flags,
                # V4: Epistemic tagging fields
                'epistemic_type': getattr(stmt, 'epistemic_type', 'unknown'),
                'source': getattr(stmt, 'source', 'reporter'),
                'polarity': getattr(stmt, 'polarity', 'asserted'),
                'evidence_source': getattr(stmt, 'evidence_source', 'self_report'),
            })
        
        # Generate the appropriate output format based on mode
        if mode == 'structured':
            # Structured mode: Pipeline already includes p90_render_structured
            # which produces structured output - just use result.rendered_text
            rendered_output = result.rendered_text
        elif mode == 'raw':
            # Raw mode: Simple neutralization with disclaimer
            disclaimer = "═" * 70 + "\n"
            disclaimer += "                    RAW MODE (v1 Pipeline)\n"
            disclaimer += "═" * 70 + "\n"
            disclaimer += "This output was generated using the simplified v1 pipeline.\n"
            disclaimer += "No advanced decomposition, classification, or provenance\n"
            disclaimer += "analysis was performed. For full analysis, use Prose mode.\n"
            disclaimer += "─" * 70 + "\n\n"
            rendered_output = disclaimer + (result.rendered_text or '')
        elif no_prose:
            rendered_output = None
        else:
            # Prose mode: Normal rendered text
            rendered_output = result.rendered_text
        
        # Convert to dict with comprehensive structure
        output = {
            'id': str(uuid4())[:8],
            'timestamp': datetime.now().isoformat(),
            'status': result.status.value,
            'input': source,
            'rendered_text': rendered_output,
            'statements': [s.model_dump() for s in structured.statements],
            
            # NEW: Atomic statements from decomposition
            'atomic_statements': atomic_statements_output,
            
            'entities': [e.model_dump() for e in structured.entities],
            'events': [e.model_dump() for e in structured.events],
            'uncertainties': [u.model_dump() for u in structured.uncertainties],
            'diagnostics': [
                {'level': d.level, 'code': d.code, 'message': d.message}
                for d in result.diagnostics
            ],
            
            # Identifiers extracted from the narrative
            'identifiers': [
                {
                    'id': ident.id,
                    'type': ident.type.value if hasattr(ident.type, 'value') else str(ident.type),
                    'value': ident.value,
                    'original_text': ident.original_text,
                    'confidence': ident.confidence,
                }
                for ident in result.identifiers
            ],
            
            # Stats
            'stats': {
                'segments': len(result.segments),
                'statements': len(structured.statements),
                'atomic_statements': len(atomic_statements_output),
                'entities': len(structured.entities),
                'events': len(structured.events),
                'transformations': sum(len(s.transformations) for s in structured.statements),
                'identifiers': len(result.identifiers),
            },
            
            # Metadata header (request info)
            'metadata': {
                'request_id': result.request_id,
                'processing_time_ms': result.processing_duration_ms,
                'input_length': len(text),
                'output_length': len(result.rendered_text or ''),
                'pipeline': MODES.get(mode, 'default'),
                'mode': mode,
                'no_prose': no_prose,
                'clean_report': report.record.options['clean_report'],
                'llm_mode': use_llm,
                'llm_available': rephrasing_available(),
                'ai_review': ai_review,
                'ai_review_provider': ai_review_provider if ai_review else None,
                'version': __version__,
            },
            
            # Extracted metadata (from content)
            'extracted': identifiers_by_type,
            
            # Diff data for visualization
            'diff_data': structured.diff_data.model_dump() if structured.diff_data else None,
            # How the report was made
            'record': report.record.as_dict(),
            # Who the labels stand for. The page keeps it out of the history
            'details': report.details.model_dump(exclude_none=True) if report.details else None,
        }
        
        return jsonify(output)
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500


# =============================================================================
# Streaming Transform (SSE)
# =============================================================================

class LogCapture(logging.Handler):
    """
    Logging handler that captures logs to a queue for SSE streaming.
    Strips ANSI color codes and extracts structured data from structlog output.

    Only the lines of ONE request reach its queue: the engine binds the
    request's id into every log line, and this handler keeps only the lines
    that carry the id it was created with. Two requests at the same moment
    no longer show each other's logs.
    """
    
    # Regex to strip ANSI escape codes
    ANSI_ESCAPE = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    REQUEST_ID = re.compile(r'request_id=([0-9a-fA-F-]{36})')
    
    def __init__(self, log_queue, request_id=None):
        super().__init__()
        self.log_queue = log_queue
        self.request_id = request_id
        self.setFormatter(logging.Formatter('%(message)s'))
    
    def emit(self, record):
        try:
            raw_msg = self.format(record)
            
            # Strip ANSI color codes first!
            msg = self.ANSI_ESCAPE.sub('', raw_msg)
            
            # Keep only this request's lines. A line with no request_id at all
            # (the system lines the page adds itself) always passes.
            if self.request_id is not None:
                found = self.REQUEST_ID.search(msg)
                if found and found.group(1) != self.request_id:
                    return
            
            # Extract channel from the message (structlog puts it as channel=XXX)
            channel = 'SYSTEM'
            channel_match = re.search(r'channel=(\w+)', msg)
            if channel_match:
                channel = channel_match.group(1)
            
            # Extract pass name
            pass_name = None
            pass_match = re.search(r'pass=(\w+)', msg)
            if pass_match:
                pass_name = pass_match.group(1)
            
            # Extract the event name (word after [info] or [debug])
            event_match = re.search(r'\]\s+(\w+)\s+\[', msg)
            display_msg = event_match.group(1) if event_match else msg[:80]
            
            self.log_queue.put({
                'type': 'log',
                'level': record.levelname.lower(),
                'channel': channel,
                'pass': pass_name,
                'message': display_msg,
                'timestamp': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[LogCapture ERROR] {e}")
            self.log_queue.put({
                'type': 'log',
                'level': 'error',
                'channel': 'SYSTEM',
                'message': f'LogCapture error: {e}',
                'timestamp': datetime.now().isoformat()
            })


@app.route('/api/transform-stream', methods=['POST'])
def transform_stream():
    """Transform with real-time streaming logs via Server-Sent Events."""
    data = request.json
    text = data.get('text', '')
    use_llm = data.get('use_llm', False)
    mode = data.get('mode', 'prose')
    clean_report = bool(data.get('clean_report', False))
    details = data.get('details')      # None: everything stays, unless clean_report says otherwise
    no_prose = data.get('no_prose', False)
    ai_review = bool(data.get('ai_review', False))
    ai_review_provider = data.get('ai_review_provider') or 'auto'
    log_level = data.get('log_level', 'info')  # info, verbose, debug
    selection = data.get('selection')  # None: the Engine's default (strict)
    profile = data.get('profile')      # None: the Engine's default (law enforcement)
    
    if not isinstance(text, str) or not text.strip():
        return jsonify({'error': 'No text provided'}), 400
    
    def generate():
        log_queue = queue.Queue()
        request_id = str(uuid4())
        result_holder = {'result': None, 'error': None, 'handler': None}
        
        def run_transform():
            try:
                # Configure channel-aware logging for this request
                # This must happen FIRST, before we add our handler
                configure_logging(level=log_level, force=True)
                
                # NOW add our handler AFTER configure_logging has set up structlog
                # (basicConfig with force=True removes handlers, so we add after).
                # The handler keeps only the lines of THIS request_id: the engine
                # binds the id into every log line, so two requests at the same
                # moment no longer show each other's logs.
                handler = LogCapture(log_queue, request_id=request_id)
                py_level = logging.DEBUG if log_level == 'debug' else logging.INFO
                handler.setLevel(py_level)
                
                # Add filter to only capture ntnrt logs
                class NTNRTFilter(logging.Filter):
                    def filter(self, record):
                        return record.name.startswith('ntnrt')
                
                handler.addFilter(NTNRTFilter())
                
                # Add to root logger to catch all ntnrt.* loggers
                root_logger = logging.getLogger()
                root_logger.addHandler(handler)
                result_holder['handler'] = handler
                
                log_queue.put({
                    'type': 'log', 
                    'level': 'info', 
                    'channel': 'SYSTEM',
                    'message': f'Pipeline: {MODES.get(mode, "default")} (mode: {mode})', 
                    'timestamp': datetime.now().isoformat()
                })
                
                log_queue.put({
                    'type': 'log', 
                    'level': 'info', 
                    'channel': 'PIPELINE',
                    'message': f'Processing {len(text)} characters...', 
                    'timestamp': datetime.now().isoformat()
                })
                
                try:
                    report = make_report(text, mode, clean_report, use_llm, ai_review and ai_review_provider, details,
                                         request_id=request_id, selection=selection, profile=profile)
                except ValueError as e:
                    # An unknown choice is the caller's error, not a server fault
                    result_holder['error'] = str(e)
                    return  # `finally` below ends the stream
                if report.status == 'refused':
                    result_holder['error'] = report.diagnostics[0].message
                    return  # `finally` below ends the stream
                result_holder['result'] = report

                log_queue.put({
                    'type': 'log', 
                    'level': 'info', 
                    'channel': 'SYSTEM',
                    'message': f'Transform complete: {report.status}', 
                    'timestamp': datetime.now().isoformat()
                })
                
            except Exception as e:
                import traceback
                result_holder['error'] = str(e)
                log_queue.put({
                    'type': 'error', 
                    'channel': 'SYSTEM',
                    'message': str(e), 
                    'timestamp': datetime.now().isoformat()
                })
                traceback.print_exc()
            finally:
                log_queue.put({'type': 'done'})
        
        # Start transform in background thread
        thread = threading.Thread(target=run_transform)
        thread.start()
        
        # Stream logs as they arrive
        while True:
            try:
                item = log_queue.get(timeout=30)  # 30 second timeout
                
                if item['type'] == 'done':
                    break
                
                yield f"data: {json.dumps(item)}\n\n"
                
            except queue.Empty:
                # Send keepalive
                yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"
        
        # Wait for thread to finish
        thread.join(timeout=5)
        
        # Remove handler from root logger
        if result_holder.get('handler'):
            logging.getLogger().removeHandler(result_holder['handler'])
        
        # Send final result
        if result_holder['error']:
            yield f"data: {json.dumps({'type': 'error', 'message': result_holder['error']})}\n\n"
        elif result_holder['result']:
            report = result_holder['result']
            # A clean report's source does not have the original text
            result, structured, source = report.result, report.content, report.source
            
            # Build atomic statements
            atomic_statements_output = []
            for stmt in result.atomic_statements:
                stmt_type = stmt.type_hint.value if hasattr(stmt.type_hint, 'value') else str(stmt.type_hint)
                atomic_statements_output.append({
                    'id': stmt.id,
                    'type': stmt_type,
                    'text': stmt.text,
                    'segment_id': stmt.segment_id,
                    'confidence': stmt.confidence,
                    'clause_type': stmt.clause_type,
                    'connector': stmt.connector,
                    'derived_from': stmt.derived_from,
                    'flags': stmt.flags,
                    # V4: Epistemic tagging fields
                    'epistemic_type': getattr(stmt, 'epistemic_type', 'unknown'),
                    'source': getattr(stmt, 'source', 'reporter'),
                    'polarity': getattr(stmt, 'polarity', 'asserted'),
                    'evidence_source': getattr(stmt, 'evidence_source', 'self_report'),
                })
            
            # Generate the appropriate output format based on mode
            if mode == 'structured':
                # Pipeline already includes p90_render_structured
                # which produces structured output - just use result.rendered_text
                rendered_output = result.rendered_text
            elif mode == 'raw':
                disclaimer = "═" * 70 + "\n"
                disclaimer += "                    RAW MODE (v1 Pipeline)\n"
                disclaimer += "═" * 70 + "\n"
                disclaimer += "This output was generated using the simplified v1 pipeline.\n"
                disclaimer += "No advanced decomposition, classification, or provenance\n"
                disclaimer += "analysis was performed. For full analysis, use Prose mode.\n"
                disclaimer += "─" * 70 + "\n\n"
                rendered_output = disclaimer + (result.rendered_text or '')
            elif no_prose:
                rendered_output = None
            else:
                rendered_output = result.rendered_text
            
            output = {
                'type': 'result',
                'id': str(uuid4())[:8],
                'timestamp': datetime.now().isoformat(),
                'status': result.status.value,
                'input': source,
                'rendered_text': rendered_output,
                'statements': [s.model_dump() for s in structured.statements],
                'atomic_statements': atomic_statements_output,
                'entities': [e.model_dump() for e in structured.entities],
                'events': [e.model_dump() for e in structured.events],
                'uncertainties': [u.model_dump() for u in structured.uncertainties],
                'diagnostics': [
                    {'level': d.level, 'code': d.code, 'message': d.message}
                    for d in result.diagnostics
                ],
                'identifiers': [
                    {
                        'id': ident.id,
                        'type': ident.type.value if hasattr(ident.type, 'value') else str(ident.type),
                        'value': ident.value,
                        'original_text': ident.original_text,
                        'confidence': ident.confidence,
                    }
                    for ident in result.identifiers
                ],
                'stats': {
                    'segments': len(result.segments),
                    'statements': len(structured.statements),
                    'atomic_statements': len(atomic_statements_output),
                    'entities': len(structured.entities),
                    'events': len(structured.events),
                    'transformations': sum(len(s.transformations) for s in structured.statements),
                    'identifiers': len(result.identifiers),
                },
                'metadata': {
                    'request_id': result.request_id,
                    'processing_time_ms': result.processing_duration_ms,
                    'input_length': len(text),
                    'output_length': len(result.rendered_text or ''),
                    'pipeline': mode,
                    'no_prose': no_prose,
                    'clean_report': report.record.options['clean_report'],
                    'llm_mode': use_llm,
                    'llm_available': rephrasing_available(),
                    'ai_review': ai_review,
                    'ai_review_provider': ai_review_provider if ai_review else None,
                    'version': __version__,
                },
                # Extracted identifiers by type (same as regular endpoint)
                'extracted': {},
                # Diff data for visualization
                'diff_data': structured.diff_data.model_dump() if structured.diff_data else None,
                # How the report was made
                'record': report.record.as_dict(),
                # Who the labels stand for. The page keeps it out of the history
                'details': report.details.model_dump(exclude_none=True) if report.details else None,
            }
            
            # Build extracted identifiers by type
            for ident in result.identifiers:
                ident_type = ident.type.value if hasattr(ident.type, 'value') else str(ident.type)
                if ident_type not in output['extracted']:
                    output['extracted'][ident_type] = []
                output['extracted'][ident_type].append({
                    'value': ident.value,
                    'confidence': ident.confidence,
                })
            
            yield f"data: {json.dumps(output)}\n\n"
    
    return Response(generate(), mimetype='text/event-stream')


def _history_path(item_id):
    """Path of a history item, or None if the id is not a plain identifier."""
    if not re.fullmatch(r'[A-Za-z0-9-]{1,64}', str(item_id or '')):
        return None
    return HISTORY_DIR / f"{item_id}.json"


@app.route('/api/history', methods=['GET'])
def get_history():
    """Get transformation history."""
    history = []
    
    for file in sorted(HISTORY_DIR.glob('*.json'), reverse=True)[:50]:
        try:
            with open(file, encoding='utf-8') as f:
                item = json.load(f)
                history.append({
                    'id': item.get('id'),
                    'timestamp': item.get('timestamp'),
                    'preview': item.get('input', '')[:100] + '...',
                    'status': item.get('status'),
                })
        except:
            pass
    
    return jsonify(history)


@app.route('/api/history', methods=['POST'])
def save_history():
    """Save transformation to history."""
    data = request.json
    
    filepath = _history_path(data.get('id'))
    if filepath is None:
        return jsonify({'error': 'Missing or invalid id'}), 400
    
    data.pop('details', None)  # A list of names never goes into the history
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    
    return jsonify({'saved': True})


@app.route('/api/history/<item_id>', methods=['GET', 'DELETE'])
def get_history_item(item_id):
    """Get a specific history item, or delete it."""
    filepath = _history_path(item_id)

    if filepath is None or not filepath.exists():
        return jsonify({'error': 'Not found'}), 404

    if request.method == 'DELETE':
        filepath.unlink()
        return jsonify({'deleted': True})

    with open(filepath, encoding='utf-8') as f:
        return jsonify(json.load(f))


@app.route('/api/history', methods=['DELETE'])
def clear_history():
    """Delete every saved history item. The page's 'Clear' button must not
    leave narratives on disk while the list looks empty."""
    removed = 0
    for file in HISTORY_DIR.glob('*.json'):
        try:
            file.unlink()
            removed += 1
        except OSError:
            pass
    return jsonify({'deleted': removed})


@app.route('/api/examples', methods=['GET'])
def get_examples():
    """Get example narratives for testing from examples.json."""
    examples_file = Path(__file__).parent / 'examples.json'
    
    try:
        with open(examples_file, encoding='utf-8') as f:
            examples = json.load(f)
        return jsonify(examples)
    except FileNotFoundError:
        # Fallback if file is missing
        return jsonify([
            {
                'id': 'simple_1',
                'name': 'Simple Statement',
                'category': 'Simple',
                'text': 'The officer deliberately grabbed my arm.'
            }
        ])
    except json.JSONDecodeError as e:
        return jsonify({'error': f'Invalid examples.json: {e}'}), 500


def port_is_free(port: int = 5050) -> bool:
    """True if nothing is listening on the port."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) != 0


if __name__ == '__main__':
    print("NTNRT Web Interface starting...")
    configure_logging()

    port = int(os.environ.get("NTNRT_PORT", "5050"))
    # Never kill another process: if the port is taken, say so and stop.
    if not port_is_free(port):
        print(f"   Port {port} is already in use. Close the other server, "
              f"or run: NTNRT_PORT={port + 1} python web/server.py")
        sys.exit(1)

    print(f"   Open: http://localhost:{port}")
    if '--open' in sys.argv[1:]:
        threading.Timer(1, webbrowser.open, [f'http://localhost:{port}']).start()
    # Note: use_reloader=False prevents terminal signal issues (SIGTSTP)
    # that can occur with Flask's stat reloader in some environments
    app.run(host='127.0.0.1', port=port, use_reloader=False)
