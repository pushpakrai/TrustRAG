"""Optional Future AGI OpenTelemetry tracing; the question and answer are attached to the root span."""
import os
from contextlib import contextmanager
_provider=None

def setup():
    global _provider
    if _provider is not None:return _provider
    if not (os.getenv('FI_API_KEY') and os.getenv('FI_SECRET_KEY')):return None
    from fi_instrumentation import register
    from fi_instrumentation.fi_types import ProjectType
    _provider=register(project_name=os.getenv('FI_PROJECT_NAME','trustrag-pro'),project_type=ProjectType.OBSERVE,verbose=False)
    return _provider

@contextmanager
def span(name,**attributes):
    provider=setup()
    if provider is None:
        yield None
    else:
        with provider.get_tracer('trustrag.pro').start_as_current_span(name) as current:
            for key,value in attributes.items():current.set_attribute(key,value)
            yield current

def flush():
    if _provider is not None:_provider.force_flush()
