extends Sprite2D
var file_path = "/home/andreas/folding_clothes/dataset/rgb"

var frames: Array[Texture2D] = []
var current_frame: int = 0

var fps: float = 30.0
var timer: float = 0.0


func _ready() -> void:
	load_frames()


func load_frames() -> void:
	var dir = DirAccess.open(file_path)

	if dir == null:
		push_error("Could not open directory: " + file_path)
		return

	var files = dir.get_files()
	files.sort()

	for file in files:
		if file.get_extension().to_lower() in ["png", "jpg", "jpeg"]:
			var image = Image.load_from_file(file_path + "/" + file)

			if image != null:
				frames.append(ImageTexture.create_from_image(image))

	print("Loaded ", frames.size(), " frames")


func _process(delta: float) -> void:
	if frames.is_empty():
		return

	timer += delta

	if timer >= 1.0 / fps:
		timer -= 1.0 / fps

		texture = frames[current_frame]
		current_frame = (current_frame + 1) % frames.size()
