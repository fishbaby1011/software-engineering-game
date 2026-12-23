import { StrictMode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

function App() {
  const [ready, setReady] = useState(false);
  const [failure, setFailure] = useState('');
  const [attempt, setAttempt] = useState(0);
  const [dirty, setDirty] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);

  useLayoutEffect(() => {
    const timer = window.setTimeout(() => {
      setFailure(current => current || '載入時間較長，請確認網路連線，或重新載入遊戲。');
    }, 60_000);
    const listener = (event: MessageEvent) => {
      if (event.origin !== window.location.origin || event.source !== frame.current?.contentWindow) return;
      if (event.data === 'kr:ready') {
        window.clearTimeout(timer);
        setReady(true);
        setFailure('');
      } else if (event.data === 'kr:error') {
        window.clearTimeout(timer);
        setReady(false);
        setFailure('遊戲啟動失敗，請重新載入；若持續發生，請回報開發團隊。');
      } else if (event.data === 'kr:dirty:true' || event.data === 'kr:dirty:false') {
        setDirty(event.data === 'kr:dirty:true');
      }
    };
    window.addEventListener('message', listener);
    return () => {
      window.removeEventListener('message', listener);
      window.clearTimeout(timer);
    };
  }, [attempt]);

  useEffect(() => {
    if (ready) {
      frame.current?.contentWindow?.focus();
      frame.current?.contentDocument?.getElementById('canvas')?.focus({ preventScroll: true });
    }
  }, [ready]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  function restart() {
    setReady(false);
    setFailure('');
    setDirty(false);
    setAttempt(value => value + 1);
  }

  return (
    <main className="game-shell" aria-label="制衡老王">
      <section className="stage" aria-label="制衡老王遊戲">
        <iframe
          key={attempt}
          ref={frame}
          title="制衡老王遊戲畫面"
          src={`${import.meta.env.BASE_URL}game/index.html`}
          allow="autoplay"
          tabIndex={ready ? 0 : -1}
          onError={() => setFailure('遊戲無法載入，請重新嘗試。')}
        />
        {!ready && <div className="loading">
          <div className="loading-art">
            <p className="loading-brand">制衡老王</p>
            <div className="loading-crest" aria-hidden="true"><i /></div>
            <div className="loading-status" role="status" aria-live="polite">
              <h2>{failure ? '旅程尚未開始' : '正在深入地城'}</h2>
              <p>{failure || '火光未熄，旅途將續。'}</p>
            </div>
            {failure ? <button className="loading-retry" onClick={restart}>重新載入</button> :
              <div className="loading-indicator">
                <p>載入中</p>
                <div aria-hidden="true">{[0, 1, 2, 3, 4].map(index => <i key={index} />)}</div>
              </div>}
            <div className="loading-tip">
              <p>旅 途 提 示</p>
              <p>別急著前行，先在火光旁稍作喘息。</p>
            </div>
          </div>
        </div>}
      </section>
      <p className="sr-only" role="status">{ready ? '遊戲已就緒' : ''}</p>
    </main>
  );
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
