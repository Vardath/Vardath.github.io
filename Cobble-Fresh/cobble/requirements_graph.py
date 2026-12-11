"""Implementation gates are explicit, not free-form model verdicts.

The graph is not a substitute for preserving source text or proving the app.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Gate:
    name: str
    sections: tuple[int,...]
    depends_on: tuple[str,...]
    required_evidence: tuple[str,...]


GATES=(
    Gate('scope_and_reference',(1,2,3,39,40),(),
         ('original_brief_exact','owner_amendments_separate','audited_historical_capability_inventory')),
    Gate('local_models',(4,5,6,7,8,9,10,19,20),('scope_and_reference',),
         ('role_model_receipts','model_runtime_test','cpu_and_memory_measurements')),
    Gate('desktop_conversation',(14,15,21,32,33),('local_models',),
         ('native_windows_gui_launch','natural_conversation_transcript','concurrent_status_without_dispatch')),
    Gate('work_lifecycle',(13,16,17,18,35,36,37),('scope_and_reference',),
         ('durable_job_trace','crash_recovery_run','actual_run_test_receipts','amendment_fencing')),
    Gate('memory_documentation',(11,12,28),('work_lifecycle',),
         ('scoped_recall_tests','verified_retention_policy','working_document_analysis')),
    Gate('native_tools',(22,23,24,25,29,31),('work_lifecycle',),
         ('approved_tools_registry','tool_execution_evidence','real_connector_auth_and_scheduling')),
    Gate('software_and_production',(26,27,30),('native_tools','local_models'),
         ('generated_software_runtime_acceptance','completed_media_acceptance','scoped_self_development_proof')),
    Gate('end_to_end_acceptance',(38,),('desktop_conversation','work_lifecycle','memory_documentation','software_and_production'),
         ('required_windows_scenario_receipts','regression_suite','reviewed_artifact_evidence')),
    Gate('windows_release',(34,),('end_to_end_acceptance',),
         ('fresh_windows_install','verified_updater_preserves_data','installed_app_launch')),
)


def validate_graph(gates=GATES):
    names={gate.name:gate for gate in gates}
    if len(names)!=len(gates):
        raise ValueError('Gate identifiers must be unique')
    sections=tuple(section for gate in gates for section in gate.sections)
    if sorted(sections)!=list(range(1,41)):
        raise ValueError('Every original section needs exactly one primary scope gate')
    for gate in gates:
        if set(gate.depends_on)-set(names):
            raise ValueError('Unknown prerequisite')
    ordering(gates)
    if 'end_to_end_acceptance' not in names['windows_release'].depends_on:
        raise ValueError('Release must wait for verified application acceptance')
    return names


def ordering(gates=GATES):
    complete=set()
    pending=list(gates)
    out=[]
    while pending:
        ready=[g for g in pending if set(g.depends_on)<=complete]
        if not ready:
            raise ValueError('Cyclic or missing prerequisite')
        for gate in ready:
            complete.add(gate.name)
            pending.remove(gate)
            out.append(gate.name)
    return out


def next_ready(verified=(), gates=GATES):
    verified=set(verified)
    return tuple(g for g in gates
                 if g.name not in verified and set(g.depends_on)<=verified)
