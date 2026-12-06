// send.js - CORRECT modern Baileys API
const { default: makeWASocket, DisconnectReason, useMultiFileAuthState } = require('@whiskeysockets/baileys');
const P = require('pino');

const [phone, message] = process.argv.slice(2);

if (!phone || !message) {
    console.error(JSON.stringify({ error: 'Usage: node send.js <phone> <message>' }));
    process.exit(1);
}

async function connectAndSend() {
    const { state, saveCreds } = await useMultiFileAuthState('auth_info');
    
    const sock = makeWASocket({
        auth: state,
        logger: P({ level: 'silent' }),
        browser: ['WhatsApp Bot', 'Chrome', '1.0.0']
    });

    sock.ev.process(async (events) => {
        for (const [eventName, eventData] of Object.entries(events)) {
            if (eventName === 'connection.update') {
                // FIXED: eventData is the update DIRECTLY (not [0])
                const update = eventData;
                if (!update) return; // Skip undefined updates
                
                const { connection, lastDisconnect, qr } = update;
                
                if (qr) {
                    console.log(JSON.stringify({ status: 'scan_qr', qr: qr.slice(0, 50) + '...' }));
                    return;
                }
                
                if (connection === 'open') {
                    console.log('✅ Connected & authenticated');
                    try {
                        const jid = `${phone}@s.whatsapp.net`;
                        await sock.sendMessage(jid, { text: message });
                        console.log(JSON.stringify({ success: true, to: jid }));
                        process.exit(0);
                    } catch (error) {
                        console.error(JSON.stringify({ error: error.message }));
                        process.exit(1);
                    }
                }
                
                if (connection === 'close') {
                    const shouldReconnect = lastDisconnect?.error?.output?.statusCode !== DisconnectReason.loggedOut;
                    console.error(JSON.stringify({ 
                        status: 'disconnected', 
                        reason: lastDisconnect?.error?.message || 'unknown',
                        reconnect: shouldReconnect 
                    }));
                    process.exit(1);
                }
            }
            
            if (eventName === 'creds.update') {
                await saveCreds();
            }
        }
    });
}

connectAndSend().catch(err => {
    console.error(JSON.stringify({ error: err.message }));
    process.exit(1);
});
