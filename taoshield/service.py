from .domain import run, timeline, summary
from .models import Selection
from .storage import compare


def prepare(bundle, cfg=None, frame_id=None):
    """Keep the selected frame if possible, otherwise default to the first planned frame."""
    saved = bundle.analysis if not cfg and frame_id is None else None
    if cfg:
        bundle = bundle.model_copy(update={"config": cfg})
    series = timeline(bundle)
    sel = bundle.selection
    if cfg or frame_id is not None:
        wanted = frame_id or sel.frame_id
        if frame_id is None and not any(s["frame_id"] == wanted for s in series):
            wanted = series[0]["frame_id"]
        sel = Selection(frame_id=wanted)
    ready, notes = run(bundle, sel)
    return ready, series, compare(saved, ready.analysis), notes


def report(bundle, series, differences, notes):
    f = next(f for f in bundle.frames if f.frame_id == bundle.selection.frame_id)
    return dict(
        analysis=bundle.analysis,
        selection=bundle.selection,
        config=bundle.config,
        rules_version=bundle.rules_version,
        catalog=bundle.catalog.model_dump(mode="json"),
        frame=f,
        source=bundle.source,
        timeline=series,
        timeline_members=bundle.config.members[:2],
        summary=summary(series),
        differences=differences,
        notes=notes,
    )
