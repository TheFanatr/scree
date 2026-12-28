from pathlib import Path
p=Path('input.py');s=p.read_text(encoding='utf8')
n='        self._local_write_status = (0, "not observed")';assert s.count(n)==1;s=s.replace(n,n+'\n        self._local_key_release_status = (0, 0, "not observed")')
n='    def key_event(self, down: bool, keysym: int) -> None:\n        if not keysym:\n            return\n        self._send(build_key_event(down=bool(down), keysym=int(keysym)))';assert s.count(n)==1;s=s.replace(n,'    def key_event(self, down: bool, keysym: int) -> bool:\n        if not keysym:\n            return False\n        return self._send(build_key_event(down=bool(down), keysym=int(keysym)), _local_key_release=not bool(down))')
n='    def _send(self, payload: bytes) -> None:\n        with self._lock:\n            if self._closed:\n                self._local_write_status = (self._local_write_status[0], "closed")\n                return';assert s.count(n)==1;s=s.replace(n,'''    def local_key_release_observation(self) -> tuple[int, int, str]:
        """Counts only local release attempts/uncertain writes for this controller.
        Never retains key identities, adds a wire event, or claims remote delivery.
        """
        return self._local_key_release_status

    def _record_local_release(self, release: bool, outcome: str) -> None:
        if release:
            attempts, uncertain, _ = self._local_key_release_status
            self._local_key_release_status = (attempts + 1, uncertain + (outcome != "locally written"), outcome)

    def _send(self, payload: bytes, *, _local_key_release: bool = False) -> bool:
        with self._lock:
            if self._closed:
                self._local_write_status = (self._local_write_status[0], "closed")
                self._record_local_release(_local_key_release, "closed")
                return False''')
n='                self._local_write_status = (_local_attempt, "locally written")\n            except OSError as e:\n                self._local_write_status = (_local_attempt, "write failed")\n                log.debug("input send dropped: %s", e)';assert s.count(n)==1;s=s.replace(n,'''                self._local_write_status = (_local_attempt, "locally written")
                self._record_local_release(_local_key_release, "locally written")
                return True
            except OSError as e:
                self._local_write_status = (_local_attempt, "write failed")
                self._record_local_release(_local_key_release, "write failed")
                log.debug("input send dropped: %s", e)
                return False''');p.write_text(s,encoding='utf8')
p=Path('app.py');s=p.read_text(encoding='utf8');n='                    _label = _local_health.compact(_health_now, _write_observation)';assert s.count(n)==1;s=s.replace(n,n+'''
                    # Retain uncertainty across later successful pointer/keepalive
                    # writes on this controller; never display key identities or
                    # imply remote state. A fresh controller resets the count.
                    try:
                        _, _release_uncertain, _ = session.input.local_key_release_observation()
                        if _release_uncertain:
                            _label += f" · key-release locally uncertain {_release_uncertain}"
                    except (AttributeError, TypeError):
                        pass''');p.write_text(s,encoding='utf8')
