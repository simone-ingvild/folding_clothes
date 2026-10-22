extends Node2D

@onready var prompt: TextEdit = $Prompt
@onready var save_button: Button = $SaveButton
@onready var remove_data: Button = $RemoveData
@onready var addpromt: Button = $Addpromt
@onready var option_button: OptionButton = $OptionButton



func _on_addpromt_pressed() -> void:
	option_button.add_item(prompt.text)


func _on_option_button_item_selected(index: int) -> void:
	prompt.text = option_button.get_item_text(index)
