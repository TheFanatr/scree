from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text(encoding='utf-8-sig')
s=s.replace("'if spot is not None and not self.buttons:","if spot is not None and not self.buttons:").replace("self.sink.scroll_event(*spot,0,ticks)'","self.sink.scroll_event(*spot,0,ticks)")
s=s.replace('self.scroll=0.0','self.scroll=0').replace('self.scroll=max(-200.0,min(200.0,self.scroll-d/10))','self.scroll=max(-2000,min(2000,self.scroll-d))').replace('ticks=max(-50,min(50,int(self.scroll)));self.scroll-=ticks','ticks=max(-50,min(50,int(self.scroll/10)));self.scroll-=ticks*10')
p.write_text(s,encoding='utf-8')
