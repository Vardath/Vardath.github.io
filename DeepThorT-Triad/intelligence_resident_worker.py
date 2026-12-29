"""Private stdio-only entry for installed Cobble reasoning tools."""
import io
from contextlib import redirect_stdout
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))


def serve(source,sink,*,operate):
    from deepthort_local.intelligence_resident import LIVE_MODES,WARM_MODES,MAX_FRAME,encode,decode
    while raw:=source.readline(MAX_FRAME+1):
        try:
            row=decode(raw)
            if not isinstance(row,dict) or set(row)!={'mode','kind','data'}:return
            mode=row['mode']
            if not isinstance(mode,str) or mode not in LIVE_MODES:return
            kind=row['kind'];data=row['data']
            if kind=='warm':
                if mode not in WARM_MODES or data is not None:return
            elif kind!='invoke' or not isinstance(data,dict):return
            result=operate(mode,data,kind=='warm')
            if not isinstance(result,dict):return
            sink.write(encode({'mode':mode,'ok':True,'result':result}))
            sink.flush()
        except (OSError,RuntimeError,ValueError,AssertionError,TypeError,KeyError,ImportError):
            # Parent falls back to the established one-shot operation; no user
            # prompts, paths or data are echoed into diagnostics.
            return


def main():
    from deepthort_local.intelligence_mode_readiness import ensure,runtime_read_guard,mode_refresh_guard
    from deepthort_local.intelligence_mode_fixtures import run_fixture
    from deepthort_local.intelligence_plugins import installed
    from deepthort_local.intelligence_resident import encode
    from deepthort_local.structured_source import strict_json
    from deepthort_local.triad_job import verify_root_cap
    from intelligence_library_probe import dispatch
    verify_root_cap()
    def operate(mode,data,warm):
        old=sys.stdin
        try:
            with redirect_stdout(io.StringIO()) as output:
                check=None
                if not installed(ROOT):
                    with mode_refresh_guard(ROOT,mode):
                        check=ensure(ROOT,mode)
                if warm:
                    if not check or check.get('evidence')!='new_verified_fixture':
                        run_fixture(mode)
                    return {'verified_fixture':True}
                sys.stdin=io.StringIO(encode(data).decode('ascii'))
                dispatch([mode])
                return strict_json(output.getvalue())
        finally:
            sys.stdin=old
    # A pinned DLL remains in process memory. Hold the dependency lease until
    # eviction/Stop AI/quit rather than permit a mixed-generation interpreter.
    with runtime_read_guard(ROOT):
        serve(sys.stdin.buffer,sys.stdout.buffer,operate=operate)


if __name__=='__main__':
    main()
