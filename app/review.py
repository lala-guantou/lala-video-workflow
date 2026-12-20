def queue(d,key,chat,body):
    d.execute('INSERT OR IGNORE INTO review_outbox(key,chat,body) VALUES(?,?,?)',(key,chat,body))