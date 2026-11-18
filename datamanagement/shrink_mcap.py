"""Shrink mcap files: color -> JPEG (q95, no chroma subsampling), depth -> 16-bit PNG (lossless).

Raw sensor_msgs/Image messages become sensor_msgs/CompressedImage on the same topic;
everything else is copied untouched. mcap_to_lerobot.py reads both kinds.

Usage: python shrink_mcap.py a.mcap [b.mcap ...]   # writes a.small.mcap next to each
"""
import io, sys
import numpy as np
from PIL import Image
from mcap.reader import make_reader
from mcap.writer import Writer
from rosbags.typesys import Stores, get_typestore

ts = get_typestore(Stores.ROS2_LYRICAL)
CI = "sensor_msgs/msg/CompressedImage"
CI_DEF = ts.generate_msgdef(CI, ros_version=2)[0].encode()


def compress(raw):
    """Image -> CompressedImage (bytes), lossless for depth."""
    m = ts.deserialize_cdr(raw, "sensor_msgs/msg/Image")
    h, w, step, enc = m.height, m.width, m.step, m.encoding
    buf = io.BytesIO()
    if enc == "16UC1":
        a = np.frombuffer(m.data, "<u2").reshape(h, step // 2)[:, :w]
        Image.fromarray(a).save(buf, "PNG", compress_level=6)
        fmt = "16UC1; png"
    else:
        assert enc in ("rgb8", "bgr8"), enc
        a = m.data.reshape(h, step)[:, : w * 3].reshape(h, w, 3)
        Image.fromarray(a if enc == "rgb8" else a[..., ::-1]).save(buf, "JPEG", quality=95, subsampling=0)
        fmt = "rgb8; jpeg"
    msg = ts.types[CI](header=m.header, format=fmt, data=np.frombuffer(buf.getvalue(), np.uint8))
    return ts.serialize_cdr(msg, CI)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        out = path.removesuffix(".mcap") + ".small.mcap"
        with open(path, "rb") as f, open(out, "wb") as g:
            w = Writer(g)
            w.start()
            schemas, channels = {}, {}
            for s, c, m in make_reader(f).iter_messages():
                img = s.name == "sensor_msgs/msg/Image"
                if c.id not in channels:
                    name, data = (CI, CI_DEF) if img else (s.name, s.data)
                    if name not in schemas:
                        schemas[name] = w.register_schema(name, s.encoding, data)
                    channels[c.id] = w.register_channel(c.topic, c.message_encoding, schemas[name], c.metadata)
                w.add_message(channels[c.id], m.log_time, compress(m.data) if img else m.data, m.publish_time, m.sequence)
            w.finish()
        print(path, "->", out)
