
from Core.tracing import trace_calls


class TraceableService:

    __trace_methods__ = ("execute",)

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

        for method_name in cls.__trace_methods__:

            method = cls.__dict__.get(method_name)

            if method is None:
                continue

            if not callable(method):
                continue

            setattr(
                cls,
                method_name,
                trace_calls()(method),
            )
