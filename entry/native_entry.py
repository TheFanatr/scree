"""Experimental native one-file entry; --packaging-self-test never contacts a Mac."""
import multiprocessing
import sys

if __name__ == '__main__' and any(x in sys.argv[1:] for x in ('--generated-hosted-lineage-parent','--generated-hosted-lineage-leaf')):
    from native_hosted_lineage_fixture import main as hosted_lineage
    raise SystemExit(hosted_lineage())
if __name__ == '__main__' and any(x in sys.argv[1:] for x in ('--generated-local-presentation-workspaces','--generated-local-presentation-workspaces-test')):
    # Explicit local-only route, never accepts mixed real session flags or a host.
    if sys.argv[1:] not in (['--generated-local-presentation-workspaces'],['--generated-local-presentation-workspaces-test']):
        print("Generated workspace requires its flag alone.",file=sys.stderr)
        raise SystemExit(2)
    from isharescreen.frontend.desktop.generated_workspace_shell import main as generated_workspace
    raise SystemExit(generated_workspace(test=sys.argv[1].endswith('-test')))

if __name__ == '__main__' and '--generated-workspace-settings' in sys.argv[1:]:
    if sys.argv[1:] != ['--generated-workspace-settings']:
        raise SystemExit(2)
    from native_workspace_settings_fixture import main as generated_settings
    raise SystemExit(generated_settings())

if __name__ == '__main__' and '--generated-retained-repaint' in sys.argv[1:]:
    if sys.argv[1:] != ['--generated-retained-repaint']:
        raise SystemExit(2)
    from native_repaint_fixture import main as generated_repaint
    raise SystemExit(generated_repaint())

if __name__ == '__main__' and '--generated-local-ui-health' in sys.argv[1:]:
    # Exact generated-only native title acceptance. No ordinary session path.
    if sys.argv[1:] != ['--generated-local-ui-health']:
        print("Generated local UI health requires its flag alone.",file=sys.stderr)
        raise SystemExit(2)
    from native_ui_health_fixture import main as generated_health
    raise SystemExit(generated_health())

if __name__ == '__main__':
    if '--generated-local-visual' in sys.argv[1:]:
        from isharescreen.tui.entry import main as local_entry
        raise SystemExit(local_entry())
    multiprocessing.freeze_support()

if __name__ == '__main__':
    if '--parent-startup-fixture' in sys.argv:
        from native_startup_fixture import before_watchdog
        before_watchdog()
    from native_lifecycle import install_parent_death_watchdog
    install_parent_death_watchdog()
    if '--licenses' in sys.argv:
        from pathlib import Path
        try:
            notices = (Path(__file__).resolve().parent / 'licenses' / 'THIRD-PARTY-NOTICES.txt').read_bytes()
            sys.stdout.buffer.write(notices)
            sys.stdout.buffer.flush()
        except OSError as error:
            print(f'iShareScreen: cannot read or write license notices: {error}', file=sys.stderr)
            raise SystemExit(1)
        raise SystemExit(0)
    if '--parent-startup-fixture' in sys.argv:
        from native_startup_fixture import after_watchdog
        after_watchdog()
        raise SystemExit(0)
    if '--lifecycle-fixture-child' in sys.argv:
        from native_fixture import run_child
        run_child()
        raise SystemExit(0)
    if '--lifecycle-fixture-gui' in sys.argv:
        from native_fixture import prepare_gui
        prepare_gui()
        sys.argv.remove('--lifecycle-fixture-gui')

from isharescreen.tui.entry import main

if __name__ == '__main__' and '--packaging-self-test' in sys.argv:
    import json, subprocess
    from pathlib import Path
    from isharescreen.launcher import session_command
    import av, aioquic, aiohttp, numpy, cryptography, Crypto
    import glfw, sounddevice, rendercanvas
    import wgpu.backends.wgpu_native
    from isharescreen.frontend.wt import server
    command = session_command()
    result = subprocess.run(command + ['--host', 'unused.invalid', '--help'], capture_output=True, text=True, timeout=45)
    assert result.returncode == 0, (result.returncode,result.stdout,result.stderr)
    assert '--host' in result.stdout, result.stdout
    static = Path(server.__file__).parent / 'static'
    assert static.is_dir() and any(static.glob('*.html')), static
    assert '__compiled__' in globals(), 'self-test must run from compiled binary'
    print(json.dumps({'compiled':True, 'child_command':command, 'child_cli_help':True, 'native_dependencies_imported':True, 'viewer_assets_present':True},indent=2))
    raise SystemExit(0)

if __name__ == '__main__':
    raise SystemExit(main())

