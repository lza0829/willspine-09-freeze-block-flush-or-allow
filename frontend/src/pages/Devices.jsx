import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Devices() {
  const [list, setList] = useState([]);
  const load = async () => setList((await api.devices()).列表 || []);
  useEffect(() => { load().catch(console.error); }, []);
  return (
    <div>
      <h1>端签页</h1>
      <p className="lead">边端登记。会话、遗言、投递都挂在端下面。</p>
      <div className="row">
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>名称</th><th>站点</th><th>启用</th></tr></thead>
          <tbody>
            {list.map((d) => (
              <tr key={d.id}>
                <td>{d.id}</td><td>{d.name}</td><td>{d.site}</td><td>{d.active}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
