"""Process-local privacy and compatible native startup policy for Triad."""
import os

_WINDOWS_CPU_CAPS={'OV_CPU_MAX_ISA':'AVX2','ONEDNN_MAX_CPU_ISA':'AVX2','DNNL_MAX_CPU_ISA':'AVX2'}

def configure_native_cpu(*,platform=None,environment=None):
    """Use the supported AVX2 baseline on Windows native worker processes.

    OpenVINO 2026.4.1 supports its CPU ISA cap in release builds. Windows
    virtual runners can advertise AMX while OS tile state is unusable, leading
    to STATUS_ILLEGAL_INSTRUCTION in generation after a successful load.
    Select the same ISA baseline as the owner's i5-7500 before native imports.
    This does not change CPU/RAM/thread ceilings or any user-wide setting.
    """
    platform=os.name if platform is None else platform
    environment=os.environ if environment is None else environment
    if platform!='nt':return {}
    for name,value in _WINDOWS_CPU_CAPS.items():environment[name]=value
    return dict(_WINDOWS_CPU_CAPS)


def disable_openvino_telemetry():
    configure_native_cpu()  # before importing OpenVINO/oneDNN in this worker
    # The pinned runtime depends on openvino-telemetry. Its opt-out CLI may
    # itself send a final analytics event; avoid touching user-wide consent
    # settings or making network calls from the private inference worker.
    from openvino_telemetry.utils.opt_in_checker import OptInChecker, ConsentCheckResult
    from openvino_telemetry.utils.sender import TelemetrySender
    def declined(self,*args,**kwargs):
        return ConsentCheckResult.DECLINED
    def discard(self,*args,**kwargs):
        return None
    OptInChecker.check=declined
    TelemetrySender.send=discard
