function videoId(link) {
  try {
    const url = new URL(link.trim());
    if(!["https:","http:"].includes(url.protocol) || url.port || url.username || url.password) return null;
    const host = url.hostname.toLowerCase().replace(/^www\./,"");
    const parts = url.pathname.split("/");
    let id;
    if(host==="youtu.be") id=parts[1];
    else if(["youtube.com","m.youtube.com","music.youtube.com"].includes(host)) {
      if(parts[1]==="watch") id=url.searchParams.get("v");
      else if(["shorts","embed","live","v"].includes(parts[1])) id=parts[2];
    }
    return id && /^[a-zA-Z0-9_-]{11}$/.test(id) ? id : null;
  } catch {return null;}
}
