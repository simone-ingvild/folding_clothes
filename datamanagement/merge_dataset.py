
from pathlib import Path
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.datasets.dataset_tools import merge_datasets

# 1. Indlæs dine lokale datasets som objekter via deres sti
dataset1 = LeRobotDataset(root="/work/WRNF/lerobot_dataset_5x10/", repo_id = "favn/folding_shirts")
dataset2 = LeRobotDataset(root="/work/WRNF/lerobot_dataset_ufold/", repo_id = "favn/folding_shirts")

# 2. Saml dem i en liste
datasets_to_merge = [dataset1, dataset2]

# 3. Kør merge_datasets med de korrekte argumentnavne
# Vi giver den listen af datasets, navnet på det nye repo id, og hvor det skal gemmes lokalt
merged_dataset = merge_datasets(
    datasets=datasets_to_merge,
    output_repo_id="favn/ufold_fold_5x10",
    output_dir=Path("/work/WRNF/lerobot_dataset_ufold_fold_5x10/")
)

print("Mapperne er nu flettet succesfuldt til den nye lokation!")
