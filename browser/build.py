"""After npm run build -- --base /cart-rescue-ai/ in frontend, run this from the repo root."""
from pathlib import Path
import json,shutil
import joblib

out=Path("frontend/dist")
learner=json.loads(Path("backend/xgboost_abandonment.json").read_text())["learner"]
base=float(learner["learner_model_param"]["base_score"].strip("[]"))
cal=joblib.load("backend/calibration_isotonic.json")
trees=[[t[k] for k in ("left_children","right_children","split_indices","split_conditions")]
       for t in learner["gradient_booster"]["model"]["trees"]]
(out/"trees.json").write_text(json.dumps(dict(base=base,trees=trees,x=cal.X_thresholds_.tolist(),y=cal.y_thresholds_.tolist())))
for name in ("local.mjs","score.mjs"):
    shutil.copyfile("browser/"+name,out/name)
index=out/"index.html"
html=index.read_text(encoding="utf8")
html=html.replace("<head>",'<head><script type="module" src="./local.mjs"></script>')
html=html.replace("<body>",'<body><div style="padding:10px;text-align:center;background:#123550;color:white;font:14px system-ui">Browser lab · Live XGBoost scores, simulated interventions and payments · Data stays in this tab</div>')
index.write_text(html,encoding="utf8")
