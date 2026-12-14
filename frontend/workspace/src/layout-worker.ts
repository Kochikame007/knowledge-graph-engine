import { arrange, type LayoutInput } from './layout';

self.addEventListener('message', (event: MessageEvent<LayoutInput>) => {
  self.postMessage(arrange(event.data));
});
