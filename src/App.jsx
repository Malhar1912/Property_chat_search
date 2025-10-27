import React, { useState } from 'react';

export default function App(){
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);

  async function send(){
    if(!input.trim()) return;
    const userMsg = {role:'user', text: input};
    setMessages(m=>[...m, userMsg]);
    setLoading(true);
    try{
      const res = await fetch('/search', {
        method: 'POST',
        headers: { 'Content-Type':'application/json' },
        body: JSON.stringify({ query: input, top_k: 10 })
      });
      const j = await res.json();
      const bot = {role:'assistant', text: j.summary, cards: j.cards};
      setMessages(m=>[...m, bot]);
    }catch(e){
      setMessages(m=>[...m, {role:'assistant', text:'Sorry — search failed.'}]);
    }finally{ setLoading(false); setInput(''); }
  }

  return (
    <div style={{maxWidth:900, margin:'20px auto', fontFamily:'Arial'}}>
      <h2>Property Chat + Search (Prototype)</h2>
      <div style={{border:'1px solid #ddd', padding:12, minHeight:300}}>
        {messages.map((m,i)=> (
          <div key={i} style={{marginBottom:16}}>
            <div style={{fontWeight:m.role==='user'?'600':'700'}}>{m.role}</div>
            <div style={{marginTop:6, marginBottom:6}}>{m.text}</div>
            {m.cards && m.cards.length>0 && (
              <div style={{display:'grid', gridTemplateColumns:'repeat(2,1fr)', gap:12}}>
                {m.cards.map((c,idx)=> (
                  <div key={idx} style={{border:'1px solid #eee', padding:10, borderRadius:8}}>
                    <div style={{fontWeight:700}}>{c.title}</div>
                    <div style={{fontSize:12, color:'#666'}}>{c.city_locality}</div>
                    <div style={{marginTop:6}}>BHK: {c.bhk} • {c.price}</div>
                    <div style={{marginTop:6}}>Status: {c.possession_status}</div>
                    <div style={{marginTop:6}}>Amenities: {(c.amenities||[]).slice(0,2).join(', ')}</div>
                    <a style={{display:'inline-block', marginTop:8}} href={c.cta}>View project</a>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
      <div style={{display:'flex', marginTop:12}}>
        <input value={input} onChange={e=>setInput(e.target.value)} style={{flex:1, padding:10}} placeholder="Search: e.g. 2BHK under ₹1.2 Cr in Pune near Kharadi"/>
        <button onClick={send} disabled={loading} style={{marginLeft:8}}>Send</button>
      </div>
    </div>
  )
}
