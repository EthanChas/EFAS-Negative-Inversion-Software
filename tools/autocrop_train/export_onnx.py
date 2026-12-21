"""Export the trained checkpoint to ONNX (the app runs ONNX models with onnxruntime, as it does for AI dust). `python export_onnx.py [checkpoint] [out.onnx]`"""
import os
import sys

import numpy as np
import torch

import common

CKPT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(common.DATA, "run", "best.pt")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(common.DATA, "run", "autocropnet.onnx")


def main():
    net = common.make_net()
    if os.path.exists(CKPT):
        net.load_state_dict(torch.load(CKPT, map_location="cpu"))
    net.eval()
    x = torch.rand(1, 3, common.S, common.S)
    torch.onnx.export(net, x, OUT, input_names=["image"], output_names=["logits"], opset_version=17, dynamo=False, do_constant_folding=True)
    import onnxruntime as ort

    sess = ort.InferenceSession(OUT, providers=["CPUExecutionProvider"])
    got = sess.run(None, {"image": x.numpy()})[0]
    with torch.no_grad():
        ref = net(x).numpy()
    print("exported", OUT, os.path.getsize(OUT) // 1024, "KB; max difference from torch", float(np.abs(got - ref).max()))


if __name__ == "__main__":
    main()
