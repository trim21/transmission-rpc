from transmission_rpc import Client

client = Client()

t = client.get_torrent(1)

client.move_torrent_data(t.hash_string, location="/home/trim21/downloads/completed/")
