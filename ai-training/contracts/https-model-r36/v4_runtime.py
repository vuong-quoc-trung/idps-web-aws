"""V4 private scorer adapter. The worker pipes never persist request targets or vectors."""
import json
import math
import time

from receiver import BoundedWorker

ABI = "idps-uri100-utf8-v4"
WIDTH = 116
MODE = "OFFLINE_RESEARCH"


class V4Scorer:
    def __init__(self, projector, numeric, model, digest, ort):
        self.sha = digest
        self.projector = BoundedWorker([projector])
        self.inference = BoundedWorker([numeric, model, digest, ort, str(WIDTH)])

    def close(self):
        self.projector.close()
        self.inference.close()

    @staticmethod
    def exchange(worker, frame, deadline):
        return worker.exchange(json.dumps(frame, allow_nan=False).encode() + b"\n", deadline)

    def score(self, method, target):
        self.last_abstain_reason = None
        self.last_inference_error = False
        deadline = time.monotonic() + 0.9
        try:
            frame = dict(schema=ABI, mode=MODE, method=method, target=target)
            row = self.exchange(self.projector, frame, deadline)
            if row["status"] == "ABSTAIN":
                self.last_abstain_reason = {"TARGET_BOUND": "FRAME_BOUND"}.get(row["reason"], "INVALID_ENVELOPE")
                return None
            vector = row["vector"]
            if row["status"] != "SCORED" or len(vector) != WIDTH or not all(math.isfinite(n) for n in vector):
                raise ValueError("Invalid V4 feature frame")
            score = self.exchange(self.inference, vector, deadline)["score"]
            if not 0 <= score <= 1:
                raise ValueError("Invalid V4 score")
            return vector, score, {}
        except (OSError, ValueError, KeyError, TypeError):
            self.last_inference_error = True
            self.close()
            return None
