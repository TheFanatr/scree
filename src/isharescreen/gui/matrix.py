"""One form, one validated configuration for initial connect and relaunch."""
from dataclasses import dataclass
from html import escape
import re

CHOICES={
"codec":(("auto","Auto (stable offer)"),("hevc","HEVC 4:4:4"),("avc","H.264 / AVC")),
"tiles":(("auto","Auto (codec default)"),("1","1 tile"),("2","2 tiles"),("4","4 tiles")),
"advertise":(("auto","Auto (track window)"),("3840x2160","3840 × 2160"),("3440x1440","3440 × 1440"),("2560x1600","2560 × 1600"),("2560x1440","2560 × 1440"),("1920x1200","1920 × 1200"),("1920x1080","1920 × 1080"),("1680x1050","1680 × 1050"),("1600x900","1600 × 900"),("1366x768","1366 × 768"),("1280x720","1280 × 720"),("1024x768","1024 × 768"),("800x600","800 × 600")),
"scale":tuple((str(i/2),f"{i*50}%") for i in range(2,9)),
}
LABELS={"codec":"Codec offer","tiles":"Requested tile count","advertise":"Encoded resolution","scale":"Mac display scale"}
DEFAULTS={"codec":"auto","tiles":"auto","advertise":"auto","scale":"2.0"}
DECODER_CODEC={"libav-avc420":"avc","vt-hevc444":"hevc","libav-hevc444":"hevc","qsv-hevc444":"hevc","libav-hevc444-sw":"hevc"}
@dataclass(frozen=True)
class LaunchMatrix:
    codec: str
    tiles: str
    advertise: str
    scale: str
    decoder: str
    capture: bool
    qsv_recovery: bool
    record: bool
    qsv_queue_ms: int = 150
    qsv_ack: bool = False

    @classmethod
    def parse(cls,values):
        out={}
        for key, options in CHOICES.items():
            value=values.get(key,DEFAULTS[key])
            if value not in dict(options):raise ValueError('Choose a listed '+LABELS[key].lower()+'.')
            out[key]=value
        decoder=values.get("decoder","auto")
        need=DECODER_CODEC.get(decoder)
        if decoder!="auto" and not need:raise ValueError("Choose a listed decoder.")
        if need and out["codec"] not in ("auto",need):raise ValueError("The selected decoder does not support that codec.")
        qsv_recovery=values.get("matrix_qsv")=="on"
        if qsv_recovery and (decoder not in ("auto", "qsv-hevc444") or out["codec"]=="avc"):
            raise ValueError("Quick Sync recovery needs Auto or Quick Sync on HEVC.")
        raw=values.get("matrix_qsv_queue_ms","150")
        if not re.fullmatch(r"[0-9]{2,3}",raw):
            raise ValueError("Choose a QSV queue timeout from 50 to 700 ms.")
        timeout=int(raw)
        if not 50 <= timeout <= 700 or timeout % 10:
            raise ValueError("Choose a QSV queue timeout from 50 to 700 ms in 10 ms steps.")
        # Legacy submitted settings used one flag for both; the new form sends
        # the slider even when ACK is unchecked, so unchecked is unambiguous.
        ack=qsv_recovery and (values.get("matrix_qsv_ack")=="on"
                             or "matrix_qsv_queue_ms" not in values)
        return cls(**out,decoder=decoder,capture=values.get("matrix_capture")=="on",
                   qsv_recovery=qsv_recovery,record=values.get("matrix_record")=="on",
                   qsv_queue_ms=timeout,qsv_ack=ack)

    @property
    def wire_codec(self):
        return DECODER_CODEC.get(self.decoder,"auto") if self.codec=="auto" else self.codec

    def apply(self,cmd,env):
        for flag in ("ISS_QSV_RECOVERY", "ISS_QSV_LTR_ACK", "ISS_QSV_QUEUE_MS"):
            env.pop(flag, None)
        if self.qsv_recovery:
            env["ISS_QSV_RECOVERY"]="1"
            env["ISS_QSV_QUEUE_MS"]=str(self.qsv_queue_ms)
            if self.qsv_ack:
                env["ISS_QSV_LTR_ACK"]="1"
        if self.wire_codec != "auto":
            cmd.extend(["--codec",self.wire_codec])
            env["ISS_VIDEO_CODEC"]=self.wire_codec
        if self.tiles!="auto":
            env["ISS_TILES_PER_FRAME"]=self.tiles
        else:
            env.pop("ISS_TILES_PER_FRAME",None)

def fieldset(values,decoder_options):
    def select(key):
        chosen=values.get(key,DEFAULTS[key])
        return f'<label for="matrix-{key}">{LABELS[key]}</label><select id="matrix-{key}" name="{key}">'+''.join(
            f'<option value="{value}"'+(" selected" if value==chosen else "")+f'>{escape(label)}</option>' for value,label in CHOICES[key])+"</select>"
    decoder=values.get("decoder","auto")
    if decoder in DECODER_CODEC or decoder=="auto":
        decoder_options=re.sub(r'(<option value="'+re.escape(decoder)+r'")(?=[> ])',r"\1 selected",decoder_options,count=1)
    capture=" checked" if values.get("matrix_capture","on")=="on" else ""
    qsv=" checked" if values.get("matrix_qsv")=="on" else ""
    previous=values.get("matrix_qsv_queue_ms","150")
    timeout=previous if re.fullmatch(r"[0-9]{2,3}",previous) and 50 <= int(previous) <= 700 and int(previous)%10==0 else "150"
    ack=" checked" if values.get("matrix_qsv_ack")=="on" or (qsv and "matrix_qsv_queue_ms" not in values) else ""
    return ('<fieldset style="padding:12px;border:1px solid #555;border-radius:10px"><legend>Session test matrix</legend>'
            + ''.join(select(x) for x in CHOICES)
            + '<label for="matrix-decoder">Decoder</label><select id="matrix-decoder" name="decoder">'+decoder_options+'</select>'
            + '<label><input type="checkbox" name="matrix_capture"'+capture+'> Save bounded startup parser evidence locally</label>'
            + '<label><input type="checkbox" name="matrix_qsv"'+qsv+'> Experimental Quick Sync recovery</label>'
            + '<label><input type="checkbox" name="matrix_qsv_ack"'+ack+'> LTR ACK (requires experimental recovery)</label>'
            + '<label for="qsv-queue-ms">QSV decode queue timeout: <output id="qsv-queue-value" for="qsv-queue-ms">'+timeout+'</output> ms</label>'
            + '<input type="range" id="qsv-queue-ms" name="matrix_qsv_queue_ms" min="50" max="700" step="10" value="'+timeout+'" oninput="document.getElementById(&quot;qsv-queue-value&quot;).value=this.value">'
            + '<p>Only applies with experimental Quick Sync recovery. Keyframe recovery still has a 750 ms limit.</p>'
            + '<label><input type="checkbox" name="matrix_record"> Record a short native viewer clip (local, video only)</label>'
            + '<p>Recording adds GPU work. Leave it off when measuring performance.</p>'
            + '<p>Changes apply on connect. Requested tile count may differ from what the Mac sends.</p></fieldset>')

