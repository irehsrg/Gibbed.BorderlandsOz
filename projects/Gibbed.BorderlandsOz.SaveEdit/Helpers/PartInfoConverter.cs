/* Converts an asset path string into a friendly part annotation.
 * Part of the part-names addition; see PartInfoDatabase.cs.
 */

using System;
using System.Globalization;
using System.Windows.Data;

namespace Gibbed.BorderlandsOz.SaveEdit
{
    [ValueConversion(typeof(string), typeof(string))]
    public class PartInfoConverter : IValueConverter
    {
        public object Convert(object value, Type targetType, object parameter, CultureInfo culture)
        {
            var path = value as string;
            if (string.IsNullOrEmpty(path) == true)
            {
                return null;
            }

            return (parameter as string) == "tooltip"
                ? PartInfoDatabase.GetToolTip(path)
                : PartInfoDatabase.GetSummary(path);
        }

        public object ConvertBack(object value, Type targetType, object parameter, CultureInfo culture)
        {
            throw new NotSupportedException();
        }
    }
}
