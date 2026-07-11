from archproof.domain.models import AnalysisReport, StateEvent


class NoopTraceSink:
    def record_state(self, event: StateEvent) -> None:
        del event

    def record_report(self, report: AnalysisReport) -> None:
        del report
