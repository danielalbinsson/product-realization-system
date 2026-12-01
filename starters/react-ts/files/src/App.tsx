import { useState } from 'react';
import { message } from './domain.js';
export default function App() {
 const [count, setCount] = useState(0);
 return <main><p>Local project</p><h1>{__PROJECT_NAME_JSON__}</h1><p>{message('developer')}</p><button onClick={() => setCount(count + 1)}>Clicked {count} times</button></main>;
}
