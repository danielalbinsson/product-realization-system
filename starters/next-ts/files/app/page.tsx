import { message } from '../src/domain';
export default function Page() { return <main><p>Local project</p><h1>{__PROJECT_NAME_JSON__}</h1><p>{message('developer')}</p></main>; }
