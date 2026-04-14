from __future__ import annotations

import subprocess
import shutil
import socket
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image


def wait_for_http(url: str, timeout: float = 60.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with httpx.Client(timeout=2.0) as client:
                r = client.get(url)
                if r.status_code < 500:
                    return
        except Exception:
            pass
        time.sleep(1.0)
    raise RuntimeError(f'Timeout waiting for {url}')


def ensure_port_free(host: str, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        in_use = sock.connect_ex((host, port)) == 0
    if in_use:
        raise RuntimeError(
            f'Port {port} is already in use. '
            f'Please stop existing services on {host}:{port} before capturing demo assets.'
        )


def screenshot(edge: Path, url: str, out_file: Path) -> None:
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        # Windows 某些环境会因默认 profile/crashpad 权限导致截图失败，使用临时 profile 规避。
        profile_dir = Path(td) / 'edge-profile'
        profile_dir.mkdir(parents=True, exist_ok=True)
        base_args = [
            str(edge),
            '--disable-gpu',
            '--hide-scrollbars',
            '--no-first-run',
            '--no-default-browser-check',
            f'--user-data-dir={str(profile_dir)}',
            '--window-size=1440,900',
            f'--screenshot={str(out_file)}',
            url,
        ]

        last_error = ''
        # 在部分 Windows 环境中 --headless=new 会异常退出，保留回退参数确保可用。
        for headless_arg in ('--headless=new', '--headless'):
            cmd = [base_args[0], headless_arg, *base_args[1:]]
            result = subprocess.run(cmd, check=False, capture_output=True, text=True)
            if result.returncode == 0 and out_file.exists():
                return
            stderr = (result.stderr or '').strip()
            stdout = (result.stdout or '').strip()
            last_error = stderr or stdout or f'exit={result.returncode}'

    raise RuntimeError(f'Edge screenshot failed for {url}, detail: {last_error}')


def build_gif(png_files: list[Path], out_file: Path) -> None:
    frames = [Image.open(p).convert('P') for p in png_files if p.exists()]
    if not frames:
        return
    first, rest = frames[0], frames[1:]
    first.save(
        out_file,
        save_all=True,
        append_images=rest,
        duration=1200,
        loop=0,
    )


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    api_dir = repo / 'apps' / 'api'
    web_dir = repo / 'apps' / 'web'
    assets_dir = repo / 'docs' / 'assets'
    assets_dir.mkdir(parents=True, exist_ok=True)

    edge_candidates = [
        Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
        Path(r'C:\Program Files\Microsoft\Edge\Application\msedge.exe'),
    ]
    edge = next((p for p in edge_candidates if p.exists()), None)
    if edge is None:
        raise RuntimeError('Edge not found. Install Microsoft Edge to capture demo assets.')

    python_exe = api_dir / '.venv' / 'Scripts' / 'python.exe'
    if not python_exe.exists():
        raise RuntimeError('Backend virtual env missing. Run setup first.')

    api_proc = None
    web_proc = None
    try:
        ensure_port_free('127.0.0.1', 8000)
        ensure_port_free('127.0.0.1', 5173)

        api_proc = subprocess.Popen(
            [str(python_exe), '-m', 'uvicorn', 'retro_app.main:app', '--host', '127.0.0.1', '--port', '8000'],
            cwd=api_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        web_proc = subprocess.Popen(
            ['cmd', '/c', 'npm', 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173'],
            cwd=web_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if api_proc.poll() is not None:
            raise RuntimeError('Failed to start API process (uvicorn exited immediately).')
        if web_proc.poll() is not None:
            raise RuntimeError('Failed to start Web process (npm dev exited immediately).')

        wait_for_http('http://127.0.0.1:8000/')
        wait_for_http('http://127.0.0.1:5173/')

        # Seed a minimal profile + assets for realistic page capture.
        with httpx.Client(base_url='http://127.0.0.1:8000/api/v1', timeout=30.0) as client:
            profile = client.post('/profiles', json={'display_name': 'Demo Candidate'}).json()

            with tempfile.TemporaryDirectory() as td:
                td_path = Path(td)
                resume_file = td_path / 'demo_resume.pdf'
                recording_file = td_path / 'demo_recording.mp4'
                resume_file.write_bytes(b'%PDF-1.4 demo fixture')
                recording_file.write_bytes(b'\x00\x00\x00\x18ftypisomdemo')

                with resume_file.open('rb') as rf:
                    client.post('/assets/resume', files={'file': (resume_file.name, rf, 'application/pdf')})
                with recording_file.open('rb') as vf:
                    rec_resp = client.post('/assets/recordings', files={'file': (recording_file.name, vf, 'video/mp4')}).json()

                job_id = rec_resp['job_id']
                recording_id = rec_resp['asset_id']

                for _ in range(40):
                    status = client.get(f'/jobs/{job_id}').json()
                    if status['status'] in {'completed', 'failed'}:
                        break
                    time.sleep(0.3)

                # 预生成模拟题，确保页面存在可展示数据。
                client.post('/mock-sessions/generate', json={'profile_id': profile['profile_id'], 'recording_ids': [recording_id]})

                urls = [
                    ('resource-management.png', 'http://127.0.0.1:5173/'),
                    ('report-view.png', f'http://127.0.0.1:5173/reports?recordingId={recording_id}'),
                    ('mock-interview.png', f'http://127.0.0.1:5173/mock?recordingId={recording_id}'),
                    ('task-center.png', 'http://127.0.0.1:5173/tasks'),
                ]

                generated = []
                for file_name, url in urls:
                    out = assets_dir / file_name
                    if out.exists():
                        out.unlink()
                    screenshot(edge, url, out)
                    generated.append(out)

                legacy_upload = assets_dir / 'upload-flow.png'
                legacy_dashboard = assets_dir / 'dashboard-overview.png'
                if legacy_upload.exists():
                    legacy_upload.unlink()
                if legacy_dashboard.exists():
                    legacy_dashboard.unlink()

                build_gif(generated, assets_dir / 'app-tour.gif')

                # 兼容旧文档引用，避免历史链接失效。
                compat_map = {
                    'resource-management.png': 'upload-flow.png',
                    'task-center.png': 'dashboard-overview.png',
                }
                for src_name, dst_name in compat_map.items():
                    src = assets_dir / src_name
                    dst = assets_dir / dst_name
                    if src.exists():
                        shutil.copy2(src, dst)

        print('Generated demo assets:')
        for p in sorted(assets_dir.glob('*')):
            print(f' - {p.name}')

        return 0
    finally:
        for proc in [web_proc, api_proc]:
            if proc and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == '__main__':
    raise SystemExit(main())
