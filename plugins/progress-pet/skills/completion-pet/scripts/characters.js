/* Local, transparent artwork. Characters share the existing conversation controller. */
(() => {
  const classic = document.querySelector('.dog svg').outerHTML;
  const states = ['entrance', 'idle', 'listening', 'thinking', 'speaking', 'celebration', 'dismissal'];
  function animal(kind) {
    const cat = kind === 'cat', husky = kind === 'husky';
    const coat = cat ? '#c6bdde' : husky ? '#8595a9' : '#e7a15c';
    const dark = cat ? '#5b526c' : husky ? '#344657' : '#654331';
    const cream = cat ? '#fff5ee' : '#fff6e4';
    const scarf = cat ? '#c987a6' : husky ? '#769cba' : '#739b7e';
    const tail = cat ? `<path d="M162 160 Q221 174 205 119 Q201 106 193 115" fill="none" stroke="${dark}" stroke-width="19" stroke-linecap="round"/><path d="M162 160 Q221 174 205 119 Q201 106 193 115" fill="none" stroke="${coat}" stroke-width="13" stroke-linecap="round"/>` : `<path d="M165 160 C213 170 218 113 188 116 C166 118 177 143 192 136" fill="none" stroke="${dark}" stroke-width="24" stroke-linecap="round"/><path d="M165 160 C213 170 218 113 188 116 C166 118 177 143 192 136" fill="none" stroke="${coat}" stroke-width="18" stroke-linecap="round"/>`;
    const markings = cat ? `<path d="M105 37 L110 53 M120 34V51 M135 37L130 53" stroke="${dark}" stroke-width="5" stroke-linecap="round"/>` : husky ? `<path d="M56 69 Q69 44 95 60 L120 88 L145 60 Q171 44 184 69 L167 110 Q120 147 73 110Z" fill="${cream}"/><path d="M110 30 L120 84 L130 30Z" fill="${cream}"/>` : `<path d="M54 96 Q73 106 91 95 Q120 119 149 95 Q167 106 186 96 Q177 141 120 144 Q63 141 54 96Z" fill="${cream}"/><ellipse cx="89" cy="60" rx="10" ry="5" fill="${cream}"/><ellipse cx="151" cy="60" rx="10" ry="5" fill="${cream}"/>`;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 210" role="img" aria-label="${cat ? 'Lilac cat' : husky ? 'Blue-eyed Husky' : 'Golden Shiba'} companion">
      <ellipse class="pet-shadow" cx="120" cy="193" rx="65" ry="8" fill="#cfddd1"/>
      <g class="tail">${tail}</g>
      <ellipse cx="120" cy="149" rx="44" ry="44" fill="${coat}" stroke="${dark}" stroke-width="3"/>
      <ellipse cx="120" cy="154" rx="25" ry="32" fill="${cream}"/>
      <ellipse cx="92" cy="184" rx="23" ry="12" fill="${cream}" stroke="${dark}" stroke-width="3"/>
      <ellipse cx="148" cy="184" rx="23" ry="12" fill="${cream}" stroke="${dark}" stroke-width="3"/>
      <g class="pet-head">
        <path d="M56 75 Q42 45 57 10 Q86 15 99 44 M141 44 Q154 15 183 10 Q198 45 184 75" fill="${coat}" stroke="${dark}" stroke-width="3.5" stroke-linejoin="round"/>
        <path d="M59 52 L62 24 L85 45 M155 45 L178 24 L181 52" fill="#e6ada9"/>
        <ellipse cx="120" cy="86" rx="70" ry="58" fill="${coat}" stroke="${dark}" stroke-width="3.5"/>
        ${markings}
        <ellipse cx="120" cy="111" rx="33" ry="20" fill="${cream}"/>
        <g class="pet-eyes">
          <ellipse cx="88" cy="82" rx="12" ry="17" fill="${husky ? '#477fa6' : dark}"/><ellipse cx="152" cy="82" rx="12" ry="17" fill="${husky ? '#477fa6' : dark}"/>
          <ellipse cx="88" cy="84" rx="${cat ? 4 : 6}" ry="11" fill="${dark}"/><ellipse cx="152" cy="84" rx="${cat ? 4 : 6}" ry="11" fill="${dark}"/>
          <ellipse cx="84" cy="75" rx="4.5" ry="5.5" fill="#fff"/><ellipse cx="148" cy="75" rx="4.5" ry="5.5" fill="#fff"/>
          <circle cx="93" cy="91" r="2.5" fill="#fff"/><circle cx="157" cy="91" r="2.5" fill="#fff"/>
        </g>
        <ellipse cx="69" cy="108" rx="11" ry="5" fill="#efad9c"/><ellipse cx="171" cy="108" rx="11" ry="5" fill="#efad9c"/>
        <path d="M111 103 Q120 99 129 103 Q125 113 120 112 Q115 113 111 103Z" fill="${cat ? '#b77c91' : dark}"/>
        <ellipse class="pet-mouth" cx="120" cy="122" rx="8" ry="9" fill="#efa5a0"/>
        <path d="M120 111 Q112 126 102 116 M120 111 Q128 126 138 116" fill="none" stroke="${dark}" stroke-width="2.5" stroke-linecap="round"/>
        ${cat ? `<path d="M85 110L53 105 M85 118L51 122 M155 110L187 105 M155 118L189 122" stroke="${dark}" stroke-width="2" stroke-linecap="round"/>` : ''}
      </g>
      <path d="M80 139 Q120 152 160 139 L158 151 Q120 163 82 151Z" fill="${scarf}" stroke="${dark}" stroke-width="2"/>
      <path d="M141 152 L154 151 L157 175 L144 171Z" fill="${scarf}" stroke="${dark}" stroke-width="2"/>
    </svg>`;
  }
  const entries = [{id:'motchi',name:'Motchi',description:'The original companion',svg:classic},
    {id:'shiba',name:'Shiba',description:'Golden coat · curled tail',svg:animal('shiba')},
    {id:'husky',name:'Husky',description:'Silver coat · blue eyes',svg:window.MotchiPet?.artwork()||animal('husky')},
    {id:'cat',name:'Cat',description:'Lilac coat · curious ears',svg:animal('cat')}].map(entry => Object.freeze({...entry,states}));
  window.MotchiCharacters = Object.freeze({entries, get:id => entries.find(entry=>entry.id===id)||entries[0],
    render(container,id) { const entry=this.get(id);container.motchiPet?.destroy();container.motchiPet=null;container.innerHTML=entry.svg;container.dataset.character=entry.id;if(entry.id==='husky'&&window.MotchiPet&&container.matches('.dog,.rest-pet'))container.motchiPet=MotchiPet.mount(container,{compact:container.matches('.rest-pet')});return entry.id; }});
})();
