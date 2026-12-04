import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Events() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const load = async () => setList((await api.events(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);
  return (
    <div>
      <h1>事件读</h1>
      <p className="lead">附着、离线、投递、重连、规钉变更等流水，便于旁读主链。</p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>种类</th><th>明细</th><th>时间</th></tr></thead>
          <tbody>
            {list.map((e) => (
              <tr key={e.id}>
                <td>{e.id}</td><td>{e.kind}</td><td>{e.detail}</td><td>{e.at}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
