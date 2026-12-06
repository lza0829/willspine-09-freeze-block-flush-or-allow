import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api";

const KIND_FILTERS = ["全部", "冻结拦截", "冲投失败", "投递", "入廊", "规钉冻结", "规钉深度", "规钉", "离线", "开会话", "附着", "互证投影"];

export default function Events() {
  const [did, setDid] = useState(1);
  const [list, setList] = useState([]);
  const [kind, setKind] = useState("全部");
  const load = async () => setList((await api.events(did)).列表 || []);
  useEffect(() => { load().catch(console.error); }, [did]);

  const shown = useMemo(
    () => (kind === "全部" ? list : list.filter((e) => e.kind === kind)),
    [list, kind]
  );
  const freezeCount = list.filter((e) => e.kind === "冻结拦截").length;

  return (
    <div>
      <h1>事件读</h1>
      <p className="lead">
        附着、离线、入廊、投递、规钉变更等流水。冻结期冲投被裁决拦下时会独立落「冻结拦截」事件，
        明细带深度档、入廊阶段与轮次，可与普通「冲投失败」（如对已投件再冲）直接区分。
        当前端 {did} 最近流水里有 {freezeCount} 条冻结拦截。
      </p>
      <div className="row">
        <label>端ID<input type="number" value={did} onChange={(e) => setDid(+e.target.value || 1)} /></label>
        <label>种类筛选
          <select value={kind} onChange={(e) => setKind(e.target.value)}>
            {KIND_FILTERS.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </label>
        <button className="secondary" onClick={load}>刷新</button>
      </div>
      <div className="panel">
        <table>
          <thead><tr><th>ID</th><th>种类</th><th>明细</th><th>时间</th></tr></thead>
          <tbody>
            {shown.map((e) => (
              <tr key={e.id} className={e.kind === "冻结拦截" ? "row-block" : e.kind === "冲投失败" ? "row-fail" : ""}>
                <td>{e.id}</td>
                <td>
                  {e.kind === "冻结拦截"
                    ? <span className="tag tag-block">{e.kind}</span>
                    : e.kind === "冲投失败"
                      ? <span className="tag tag-fail">{e.kind}</span>
                      : <span className="kind-plain">{e.kind}</span>}
                </td>
                <td className="detail-cell">{e.detail}</td>
                <td>{e.at}</td>
              </tr>
            ))}
            {!shown.length && <tr><td colSpan={4} className="empty">没有该种类的事件</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
