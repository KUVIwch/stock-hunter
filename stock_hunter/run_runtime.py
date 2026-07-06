# -*- coding: utf-8 -*-
"""run_runtime.py - Stock Hunter 常驻盯盘入口"""
import sys, os, json

PROJECT = os.environ.get("STOCK_HUNTER_ROOT", "")
if not PROJECT:
    PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
sys.path.insert(0, os.path.join(PROJECT, "stock_hunter"))

if __name__ == "__main__":
    cfg_path = os.path.join(PROJECT, "config.json")
    code, name = "601126", ""
    if os.path.exists(cfg_path):
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        code = cfg.get("stock_code", code)
        name = cfg.get("stock_name", name)
    from runtime import run
    run(code, name)
