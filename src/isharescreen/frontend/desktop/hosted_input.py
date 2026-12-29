"""Strict owner-scoped native input consumer. No global hooks or transport.
The caller supplies an exact currently presented generation and focus stream."""
from __future__ import annotations
from .gpu import workspace_viewport
from ...proxy.protocol.rfb import BTN_LEFT, BTN_RIGHT, BTN_MIDDLE
from ...gui.hosted_capability import _integer,_token

# WM_KEY* virtual keys; physical identity is scan code + extended bit.
SPECIAL={0x08:0xff08,0x09:0xff09,0x0d:0xff0d,0x1b:0xff1b,0x2e:0xffff,
         0x2d:0xff63,0x24:0xff50,0x23:0xff57,0x21:0xff55,0x22:0xff56,
         0x25:0xff51,0x26:0xff52,0x27:0xff53,0x28:0xff54,0x14:0xffe5,
         0x5b:0xffeb,0x5c:0xffec,0xa0:0xffe1,0xa1:0xffe2,0xa2:0xffe3,
         0xa3:0xffe4,0xa4:0xffe9,0xa5:0xffea}
SPECIAL.update({0x70+i:0xffbe+i for i in range(24)})
MODIFIERS={0xffe3,0xffe4,0xffe9,0xffea,0xffeb,0xffec}
BUTTONS={1:BTN_LEFT,2:BTN_RIGHT,3:BTN_MIDDLE}

class HostedInput:
    def __init__(self,token,generation,sink,ctrl_as_cmd=False):
        if not _token(token) or not _integer(generation,1,2**31-1):raise ValueError("Invalid input scope")
        self.token=token;self.generation=generation;self.sink=sink;self.ctrl_as_cmd=ctrl_as_cmd
        self.sequence=0;self.epoch=0;self.focused=False;self.presentation=None;self.pending_focus=None
        self.held={};self.buttons=0;self.cursor=None;self.closed=False;self.scroll=0

    def release(self):
        # Always release only edges this exact consumer forwarded. No guessed
        # key-up, duplicate release, or retry of an uncertain write.
        self.focused=False;self.presentation=None;self.pending_focus=None;self.scroll=0
        held=tuple(dict.fromkeys(reversed(tuple(self.held.values()))));self.held.clear()
        buttons=self.buttons;self.buttons=0
        for ks in held:self.sink.key_event(False,ks)
        if buttons and self.cursor is not None:self.sink.pointer_event(0,*self.cursor)
        self.cursor=None

    def close(self):
        if not self.closed:self.closed=True;self.release()

    def fence(self,presentation):
        # presentation=(host state sequence, client W,H, exact renderer source rect)
        if self.focused and (presentation is None or presentation!=self.presentation):
            self.release()

    def _map(self,x,y,clamp):
        _,w,h,rect=self.presentation;rx,ry,rw,rh=rect
        vx,vy,vw,vh=workspace_viewport(w,h,rw,rh,fit=True)
        if not clamp and not(vx<=x<vx+vw and vy<=y<vy+vh):return None
        x=max(vx,min(vx+vw-1,x));y=max(vy,min(vy+vh-1,y))
        return (rx+min(rw-1,(x-vx)*rw//vw),ry+min(rh-1,(y-vy)*rh//vh))

    def _key(self,vk,physical,down,repeat):
        if not down:
            ks=self.held.pop(physical,None)
            if ks and ks not in self.held.values():self.sink.key_event(False,ks)
            return
        ks=self.held.get(physical)
        if ks is None:
            if repeat:return
            ks=SPECIAL.get(vk)
            if vk in (0x10,0x11,0x12):
                # Normalized host may send generic VK; decode scan/extended.
                if vk==0x10:ks=0xffe2 if physical&255==0x36 else 0xffe1
                elif vk==0x11:ks=0xffe4 if physical&256 else 0xffe3
                else:ks=0xffea if physical&256 else 0xffe9
            if self.ctrl_as_cmd and ks in (0xffe3,0xffe4):ks+=8
            if ks is None and any(v in MODIFIERS for v in self.held.values()):
                if 0x41<=vk<=0x5a:ks=vk+32
                elif 0x30<=vk<=0x39 or vk==0x20:ks=vk
            if ks is None:return # printable Unicode sent by char event
            self.held[physical]=ks
        self.sink.key_event(True,ks)

    def accept(self,row,presentation):
        self.fence(presentation)
        if self.closed:return False
        keys={"Schema","Token","Generation","Sequence","Epoch","StateSequence","Kind","A","B","C","D"}
        if not isinstance(row,dict) or set(row)!=keys or type(row["Schema"]) is not int or row["Schema"]!=1 or row["Token"]!=self.token or type(row["Generation"]) is not int or row["Generation"]!=self.generation or not _integer(row["Sequence"],1,2**63-1) or not _integer(row["Epoch"],1,2**63-1) or not _integer(row["StateSequence"],1,2**63-1):
            self.close();return False
        if row["Sequence"]!=self.sequence+1:self.close();return False
        self.sequence=row["Sequence"]
        kind=row["Kind"];a,b,c,d=(row[k] for k in ("A","B","C","D"))
        if not all(_integer(v,-32768,0x10ffff) for v in (a,b,c,d)):
            self.close();return False
        epoch=row["Epoch"]
        if kind=="blur":
            if epoch!=self.epoch or any((a,b,c,d)):self.close();return False
            self.release();return True
        if kind=="focus":
            if epoch<=self.epoch or any((a,b,c,d)):self.close();return False
            self.release();self.epoch=epoch
            if presentation is None or row["StateSequence"]!=presentation[0]:
                self.pending_focus=(epoch,row["StateSequence"]);return False
            self.focused=True;self.presentation=presentation;return True
        if epoch==self.epoch and not self.focused and self.pending_focus==(epoch,row["StateSequence"]):
            if presentation is None:return False
            if row["StateSequence"]==presentation[0]:
                self.focused=True;self.presentation=presentation;self.pending_focus=None
        if epoch!=self.epoch or not self.focused or presentation is None or row["StateSequence"]!=presentation[0]:
            self.release();return False
        if kind=="key" and 1<=a<=255 and 1<=b<=511 and c in (0,1) and d in (0,1):
            self._key(a,b,bool(c),bool(d));return True
        if kind=="char" and 32<=a<=0x10ffff and not 0xd800<=a<=0xdfff and not any((b,c,d)):
            if not any(v in MODIFIERS for v in self.held.values()):
                self.sink.key_event(True,a);self.sink.key_event(False,a)
            return True
        if kind in ("move","button","wheel") and -32768<=a<=32767 and -32768<=b<=32767:
            if kind=="move" and c==d==0:
                spot=self._map(a,b,bool(self.buttons))
                if spot is not None:self.cursor=spot;self.sink.pointer_event(self.buttons,*spot)
                return True
            if kind=="button" and c in BUTTONS and d in (0,1):
                bit=BUTTONS[c]
                if not d and not(self.buttons&bit):return True
                spot=self._map(a,b,bool(self.buttons))
                if spot is None:return True
                self.cursor=spot
                if d:self.buttons|=bit
                else:self.buttons&=~bit
                self.sink.pointer_event(self.buttons,*spot);return True
            if kind=="wheel" and -1200<=c<=1200 and -1200<=d<=1200:
                spot=self._map(a,b,False)
                if spot is not None and not self.buttons:
                    self.cursor=spot;self.scroll=max(-2000,min(2000,self.scroll-d))
                    ticks=max(-50,min(50,int(self.scroll/10)));self.scroll-=ticks*10
                    if ticks:self.sink.scroll_event(*spot,0,ticks)
                return True
        self.close();return False

