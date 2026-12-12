"""Launcher for a Hugging Face *Gradio* Space (the free Space type that runs a Python file).

It serves the same FastAPI app as `uvicorn app.main:app` -- the demo page, its API and (if configured) live mode --
on port 7860. Gradio is only mounted at /gradio so the Space runtime finds a Gradio app; the demo itself does not
use it. Locally, keep using:  .venv/bin/uvicorn app.main:app --port 8000
"""
import os

import gradio as gr
import uvicorn

from app.main import app as demo_app

# ZeroGPU Spaces refuse to start unless the app declares at least one GPU function. The demo never needs a GPU
# (it serves precomputed results; live mode calls a remote model), so this one exists only to satisfy that check
# and is never called. Elsewhere (CPU Spaces, local runs) the `spaces` package is absent and this is skipped.
try:
    import spaces

    @spaces.GPU
    def _gpu_placeholder():
        return None
except ImportError:
    pass

with gr.Blocks(title="ScribeGraph") as placeholder:
    gr.Markdown("The ScribeGraph demo is at the root of this Space: [open it](/).")

app = gr.mount_gradio_app(demo_app, placeholder, path="/gradio")

if __name__ == "__main__":
    # The Space expects the app on GRADIO_SERVER_PORT (7860). Do not use PORT: on ZeroGPU Spaces it points to a port
    # (7861) that the Space's own helper already listens on.
    uvicorn.run(app, host=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0"), port=int(os.getenv("GRADIO_SERVER_PORT", "7860")))
