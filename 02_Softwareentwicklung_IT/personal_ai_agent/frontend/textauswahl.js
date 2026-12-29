// Text im Chat gezielt markieren (Issue #790).
//
// Zum Weiterscrollen zieht man den Auswahlgriff an den Bildschirmrand. Dort liegt die Kopfzeile, und der Browser
// setzt das Ende der Auswahl dann an den Anfang des Chats: Alles darüber war markiert und wurde mitkopiert.
// Deshalb ist während einer Auswahl nur markierbar, was seit ihrem Beginn zu sehen war. Beim Scrollen kommt
// jede Nachricht dazu, sobald sie ins Bild rückt. Ohne Auswahl ist alles wie immer.
(() => {
    const KLASSE = 'nicht-gesehen';
    const chat = document.getElementById('chat-container');
    const liste = document.getElementById('messages');
    if (!chat || !liste) return;
    let aktiv = false;

    const sichtbar = (el, rahmen) => {
        const r = el.getBoundingClientRect();
        return r.bottom > rahmen.top && r.top < rahmen.bottom;
    };

    function beginnen() {
        aktiv = true;
        const rahmen = chat.getBoundingClientRect();
        const verdeckt = Array.from(liste.children).filter(el => !sichtbar(el, rahmen));
        verdeckt.forEach(el => el.classList.add(KLASSE));
    }

    function beenden() {
        aktiv = false;
        liste.querySelectorAll('.' + KLASSE).forEach(el => el.classList.remove(KLASSE));
    }

    document.addEventListener('selectionchange', () => {
        const auswahl = window.getSelection();
        const imChat = !!auswahl && !auswahl.isCollapsed
            && (liste.contains(auswahl.anchorNode) || liste.contains(auswahl.focusNode));
        if (imChat && !aktiv) beginnen();
        else if (!imChat && aktiv) beenden();
    });

    chat.addEventListener('scroll', () => {
        if (!aktiv) return;
        const rahmen = chat.getBoundingClientRect();
        liste.querySelectorAll('.' + KLASSE).forEach(el => {
            if (sichtbar(el, rahmen)) el.classList.remove(KLASSE);
        });
    }, { passive: true });
})();
