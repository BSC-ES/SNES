import sys
from pandas import DataFrame
from snes import SnesEsarchive
from snes.config import ConfigInterpolation
from mpi4py import MPI
import traceback


class SnesInterpolation(SnesEsarchive):
    """
    Attributes
    ----------

    """

    def __init__(self, config):
        """
        Initialize the SNES Interpolation class

        Parameters
        ----------
        config : Config
            Configuration object
        """
        self.variables_list = config.arguments.variables_list

        super(SnesInterpolation, self).__init__(config)

    def get_csv_info(self, csv_path):
        """
        Read the CSV file that contains all the variable specifications.

        If some of hte used columns is not set in the CSV will be filled with the default configuration.

        Parameters
        ----------
        csv_path: str
            Path to the CSV file that contains all the information.

        Returns
        -------
        DataFrame
            Table with the output variables as rows and information on columns.
        """

        csv_info = DataFrame(data=self.variables_list, columns=["var_name"])
        csv_info.loc[:, "formula"] = self.variables_list

        csv_info["var_list"] = [[] for _ in range(len(csv_info))]
        csv_info["levels"] = [[] for _ in range(len(csv_info))]
        csv_info["surface"] = None

        csv_info.loc[:, "units"] = None

        # Parsing formula:
        for i, row in csv_info.iterrows():
            formula, var_list, levels = self.parse_formula(row["formula"])
            csv_info.loc[i, "formula"] = formula
            csv_info.loc[i, "var_list"].extend(set(var_list))
            csv_info.loc[i, "levels"].extend(levels)
            csv_info.loc[i, "surface"] = False

        # csv_info.loc[:, 'var_list'] = self.variables_list
        # csv_info.loc[:, 'levels'] = [[None, None] for _ in range(len(csv_info))]
        # csv_info.loc[:, 'surface'] = False
        csv_info.loc[:, "start_month"] = 0
        csv_info.loc[:, "end_month"] = 12
        csv_info.loc[:, "daily_stats"] = ""
        csv_info.loc[:, "vert_interp"] = "vert_interp" in self.order
        csv_info.loc[:, "horiz_interp"] = "horiz_interp" in self.order
        csv_info.loc[:, "vert_interpolated_path"] = "vert_interp" in self.order
        csv_info.loc[:, "horiz_interpolated_path"] = "horiz_interp" in self.order
        csv_info.loc[:, "final_path"] = True

        csv_info = self.add_process_distribution(csv_info)

        return csv_info


def run(config_path=None):
    """
    Run
    """
    try:
        SnesInterpolation(ConfigInterpolation(conf_path=config_path)).main()
    except Exception as e:
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Critical error detected {e}, aborting MPI.",)
        print(f"Process {MPI.COMM_WORLD.Get_rank()}: Traceback:\n{traceback.format_exc()}")
        sys.stderr.write(f"Traceback:\n{traceback.format_exc()}")

        sys.stdout.flush()
        sys.stderr.flush()

        MPI.COMM_WORLD.Abort(1)


if __name__ == "__main__":
    run()
