import sqlite3, bcrypt

c = sqlite3.connect(r'd:\AI项目\life-agent\new\users.db')

for user, pwd in [('explorer','explorer123'), ('thinker','thinker123'), ('dreamer','dreamer123')]:
    new_hash = bcrypt.hashpw(pwd.encode(), bcrypt.gensalt()).decode()
    c.execute("UPDATE users SET password_hash = ? WHERE username = ?", (new_hash, user))
    print(f"{user}: password reset -> verify={bcrypt.checkpw(pwd.encode(), new_hash.encode())}")

c.commit()
c.close()
print("Done!")
