import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "ml-code-audit" / "scripts"))

import audit_ml  # noqa: E402


class TestMlGriller(unittest.TestCase):
    def test_detects_pre_split_leakage_and_test_fit_transform(self) -> None:
        leaky = """
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split

scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)
X_train, X_test, y_train, y_test = train_test_split(X_scaled, y)
X_test_bad = scaler.fit_transform(X_test)
"""
        findings = audit_ml.audit_source(leaky, "leaky.py")
        rules = [f.rule_id for f in findings]
        self.assertEqual(rules.count("ML001"), 2)
        self.assertIn("ML002", rules)

    def test_detects_accuracy_only_and_pytorch_loop_bugs(self) -> None:
        bad_torch = """
import torch
from sklearn.metrics import accuracy_score

acc = accuracy_score(y_true, y_pred)

def train_step(model, x, y, optimizer, loss_fn):
    pred = model(x)
    loss = loss_fn(pred, y)
    loss.backward()
    optimizer.step()

def evaluate_model(model, x_val):
    return model(x_val)
"""
        findings = audit_ml.audit_source(bad_torch, "bad_torch.py")
        rules = {f.rule_id for f in findings}
        self.assertIn("ML003", rules)
        self.assertIn("ML004", rules)
        self.assertIn("ML005", rules)
        self.assertIn("ML006", rules)

    def test_clean_pipeline_and_pytorch_pass(self) -> None:
        clean = """
import torch
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import accuracy_score, f1_score

torch.manual_seed(42)
X_train, X_test, y_train, y_test = train_test_split(X, y, random_state=42, stratify=y)
scaler = StandardScaler()
X_train_s = scaler.fit_transform(X_train)
X_test_s = scaler.transform(X_test)
acc = accuracy_score(y_test, y_pred)
f1 = f1_score(y_test, y_pred, average="macro")

def train_step(model, x, y, optimizer, loss_fn):
    optimizer.zero_grad(set_to_none=True)
    loss = loss_fn(model(x), y)
    loss.backward()
    optimizer.step()

def evaluate_model(model, x_val):
    with torch.inference_mode():
        return model(x_val)
"""
        findings = audit_ml.audit_source(clean, "clean.py")
        self.assertEqual(findings, [])

    def test_ipynb_notebook_with_magics_and_cross_cell_leakage(self) -> None:
        nb = {
            "cells": [
                {
                    "cell_type": "code",
                    "source": [
                        "%matplotlib inline\n",
                        "from sklearn.preprocessing import StandardScaler\n",
                        "X_all = StandardScaler().fit_transform(X)\n",
                    ],
                },
                {"cell_type": "markdown", "source": ["## Split"]},
                {
                    "cell_type": "code",
                    "source": [
                        "from sklearn.model_selection import train_test_split\n",
                        "X_tr, X_te, y_tr, y_te = train_test_split(X_all, y, random_state=42)\n",
                    ],
                },
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            nb_path = Path(tmp) / "experiment.ipynb"
            nb_path.write_text(json.dumps(nb), encoding="utf-8")
            findings = audit_ml.audit_file(nb_path)
        critical = [f for f in findings if f.rule_id == "ML001"]
        self.assertEqual(len(critical), 1)
        self.assertEqual(critical[0].cell, 0)


if __name__ == "__main__":
    unittest.main()
