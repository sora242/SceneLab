(() => {
 const byId = id => document.getElementById(id);
 const group = byId('imageReferenceGroup');
 const opener = byId('imageReferenceOpen');
 const summary = byId('imageReferenceSummary');
 const roles = [['person','人物'],['clothing','衣装'],['object','小物'],['background','背景'],
  ['style','画風'],['composition','構図・ポーズ'],['other','その他']];
 const selections = {chat: [], edit: []};
 let editCharacter = '';

 function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
 }

 function button(text, action, className = 'mutedSmall') {
  const control = element('button', text, className);
  control.type = 'button';
  control.onclick = action;
  return control;
 }

 function updateSummary() {
  const isEdit = window.currentAppView === 'edit';
  const id = isEdit ? editCharacter : selectedCharacterId;
  const character = characters.find(item => item.id === id);
  const count = selections[isEdit ? 'edit' : 'chat'].length;
  const total = count + (character?.images.length || 0);
  summary.textContent = total ? total + '枚' + (character ? ' ・ ' + character.name : '') : '';
 }

 window.imageReferenceSettings = (isEdit, action) => {
  if (group.hidden || action === 'consult') return {};
  const id = isEdit ? editCharacter : selectedCharacterId;
  const items = selections[isEdit ? 'edit' : 'chat'];
  return {
   selected_character_id: characters.some(character => character.id === id) ? id : '',
   image_references: items.map(({source, role}) => ({...source, role})),
  };
 };

 async function readImage(file) {
  const image = new Image();
  const url = URL.createObjectURL(file);
  try {
   image.src = url;
   await image.decode();
   const scale = Math.min(1, 1024 / Math.max(image.naturalWidth, image.naturalHeight));
   const canvas = document.createElement('canvas');
   canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
   canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
   canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
   const data = canvas.toDataURL('image/png');
   if (data.length > 6_000_000) throw Error('参照画像が大きすぎます。');
   return data;
  } finally {
   URL.revokeObjectURL(url);
  }
 }

 function open() {
  const isEdit = window.currentAppView === 'edit';
  const items = selections[isEdit ? 'edit' : 'chat'];
  const first = isEdit ? 2 : 1;
  const modal = element('dialog', '', 'studioImageReferences');
  const header = element('div', '', 'studioImageReferenceHeader');
  const title = element('h2', '参照画像');
  title.id = 'studioImageReferenceTitle';
  modal.setAttribute('aria-labelledby', title.id);
  header.append(title, button('閉じる', () => modal.close(), 'secondary'));
  const help = element('p', isEdit
   ? '編集元は <image1>。追加する参照画像は <image2> から指定できます。'
   : '参照画像は <image1> から順に指定できます。', 'sub');
  const list = element('div', '', 'studioImageReferenceList');
  const sourceActions = element('div', '', 'videoActions');
  const galleryChoices = element('div', '', 'studioImageReferenceGallery');
  galleryChoices.hidden = true;
  const report = element('p', '', 'sub');
  report.setAttribute('role', 'status');
  const file = element('input');
  file.type = 'file';
  file.accept = 'image/*';
  file.hidden = true;
  const resizeFile = button('ファイルから追加', () => file.click());
  const galleryButton = button('ギャラリーから追加', async () => {
   if (!galleryChoices.hidden) { galleryChoices.hidden = true; return; }
   galleryButton.disabled = true;
   report.textContent = '画像一覧を読み込んでいます…';
   try {
    await galleryOrderWrite;
    const response = await fetch('/api/gallery');
    const data = await readApiResponse(response);
    if (!response.ok) throw Error(data.error || '画像一覧を取得できませんでした。');
    if (!modal.open) return;
    galleryChoices.replaceChildren();
    for (const item of [...data.images].reverse()) {
     if (!item.info?.gallery_id) continue;
     const choice = button('', () => {
      add({gallery_id: item.info.gallery_id}, item.url);
      galleryChoices.hidden = true;
     });
     const image = element('img');
     image.src = item.url;
     image.alt = '';
     image.loading = 'lazy';
     choice.setAttribute('aria-label', item.metadata?.user_instruction || 'ギャラリー画像 ' + (galleryChoices.childElementCount + 1));
     choice.append(image);
     galleryChoices.append(choice);
    }
    report.textContent = galleryChoices.childElementCount ? '' : 'ギャラリーに画像がありません。';
    galleryChoices.hidden = !galleryChoices.childElementCount;
   } catch (error) {
    report.textContent = error.message;
   } finally {
    galleryButton.disabled = items.length >= 4;
   }
  });
  sourceActions.append(galleryButton, resizeFile, file);
  file.onchange = async () => {
   const selected = file.files[0];
   file.value = '';
   if (!selected) return;
   resizeFile.disabled = true;
   try {
    const data = await readImage(selected);
    if (modal.open) add({image_data: data}, data);
   } catch {
    report.textContent = '参照画像を読み込めませんでした。';
   } finally {
    resizeFile.disabled = items.length >= 4;
   }
  };
  const characterField = element('label', '登録済みキャラクター', 'studioImageReferenceCharacter');
  const characterSelect = element('select', '', 'select');
  characterSelect.add(new Option('使用しない', ''));
  for (const character of characters) {
   characterSelect.add(new Option(character.name + '（' + character.images.length + '枚）', character.id));
  }
  characterSelect.value = isEdit ? editCharacter : selectedCharacterId;
  characterField.append(characterSelect);
  characterSelect.onchange = () => {
   if (isEdit) editCharacter = characterSelect.value;
   else {
    byId('characterSelect').value = characterSelect.value;
    byId('characterSelect').dispatchEvent(new Event('change'));
   }
   render();
  };
  const characterImages = element('div', '', 'studioImageReferenceList');

  function add(source, url) {
   if (items.length >= 4) return;
   items.push({source, url, role: 'person'});
   report.textContent = '';
   render();
  }

  function thumbnail(url, index) {
   const card = element('div', '', 'studioImageReferenceCard');
   const image = element('img');
   image.src = url;
   image.alt = '参照画像 ' + index;
   card.append(image, element('span', '<image' + index + '>', 'sub'));
   return card;
  }

  function render() {
   list.replaceChildren();
   for (const [index, item] of items.entries()) {
    const card = thumbnail(item.url, first + index);
    const role = element('select', '', 'select');
    role.setAttribute('aria-label', '参照画像 ' + (first + index) + ' の用途');
    for (const [value, label] of roles) role.add(new Option(label, value));
    role.value = item.role;
    role.onchange = () => { item.role = role.value; };
    card.append(role, button('削除', () => { items.splice(index, 1); render(); }));
    list.append(card);
   }
   galleryButton.disabled = resizeFile.disabled = items.length >= 4;
   if (items.length >= 4) galleryChoices.hidden = true;
   const character = characters.find(item => item.id === characterSelect.value);
   characterImages.replaceChildren();
   for (const [index, item] of (character?.images || []).entries()) {
    const card = thumbnail(imageUrl(character, item), first + items.length + index);
    card.append(element('span', '人物', 'sub'));
    characterImages.append(card);
   }
   updateSummary();
  }

  modal.append(header, help, sourceActions, report, galleryChoices, list, characterField, characterImages);
  modal.addEventListener('click', event => {
   if (event.target !== modal) return;
   const bounds = modal.getBoundingClientRect();
   if (event.clientX < bounds.left || event.clientX > bounds.right ||
       event.clientY < bounds.top || event.clientY > bounds.bottom) modal.close();
  });
  modal.addEventListener('close', () => { modal.remove(); opener.focus(); }, {once:true});
  document.body.append(modal);
  render();
  modal.showModal();
 }

 opener.onclick = open;
 new MutationObserver(updateSummary).observe(group, {attributes: true, attributeFilter: ['hidden']});
 new MutationObserver(updateSummary).observe(byId('characterSelect'), {childList: true});
 byId('characterSelect').addEventListener('change', updateSummary);
 updateSummary();
})();
